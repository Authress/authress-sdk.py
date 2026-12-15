# coding: utf-8

from __future__ import absolute_import
import base64
from datetime import datetime, timedelta
import json

import jwt
import re
from urllib.parse import quote

from authress import rest
from authress.utils import service_client_token_provider, PackageVersionProvider

class UnsupportedAlgorithmError(Exception):
  """The token was signed by a key whose algorithm this SDK version does not verify, so the caller must be treated as Unauthorized.

  Upgrading the SDK adds support for newer algorithms published in the Authress JWKS. The args keep the ("Unauthorized", message) shape every other verification failure uses.
  """
  def __init__(self, algorithm, keyType):
    super().__init__("Unauthorized", f"Unsupported algorithm '{algorithm or '(none)'}' for key type '{keyType or '(none)'}'")
    self.algorithm = algorithm


MINIMUM_RSA_MODULUS_BITS = 2048
MAXIMUM_RSA_MODULUS_BITS = 8192

KEY_OF_SUPPORTED_ALGORITHM = {
  'EdDSA': { 'kty': 'OKP', 'crv': 'Ed25519' },
  'RS256': { 'kty': 'RSA', 'crv': None },
  'RS512': { 'kty': 'RSA', 'crv': None },
  'ES384': { 'kty': 'EC', 'crv': 'P-384' },
  'ES512': { 'kty': 'EC', 'crv': 'P-521' }
}


def resolve_algorithm(jwk):
  """The algorithm always comes from the JWK, the token header never selects it. A JWK without an alg uses the Authress default for its key type."""
  if isinstance(jwk.get('alg'), str) and jwk.get('alg'):
    return jwk['alg']
  if jwk.get('kty') == 'OKP' and jwk.get('crv') == 'Ed25519':
    return 'EdDSA'
  if jwk.get('kty') == 'RSA':
    return 'RS512'
  # P-256 has no default, ES256 is not verified.
  if jwk.get('kty') == 'EC' and jwk.get('crv') == 'P-384':
    return 'ES384'
  if jwk.get('kty') == 'EC' and jwk.get('crv') == 'P-521':
    return 'ES512'
  return None


def rsa_modulus_bits(jwk):
  modulus = jwk.get('n') if isinstance(jwk.get('n'), str) else ''
  try:
    return int.from_bytes(base64.urlsafe_b64decode(modulus + '=' * (-len(modulus) % 4)), 'big').bit_length()
  except ValueError:
    return 0


def is_supported(algorithm, jwk):
  expected = KEY_OF_SUPPORTED_ALGORITHM.get(algorithm)
  return expected is not None and expected['kty'] == jwk.get('kty') and expected['crv'] == jwk.get('crv')


class TokenVerifier(object):
  def __init__(self, http_client=None):
    self.http_client = http_client
    if http_client is None:
      self.http_client = rest.RESTClientObject()

    self.keyMap = dict()
    self.package_version_provider = PackageVersionProvider()

  def verify_token(self, authressCustomDomain, token, options=None):
    sanitized_domain = re.sub(r"https?://", "", authressCustomDomain).rstrip('/')
    completeIssuerUrl = f"https://{sanitized_domain}"
    if token is None:
      raise Exception("Unauthorized")

    try:
      authenticationToken = token
      unverifiedPayload = jwt.decode(authenticationToken, options={"verify_signature": False})
      headers = jwt.get_unverified_header(authenticationToken)
    except jwt.DecodeError:
      try:
        authenticationToken = service_client_token_provider.ServiceClientTokenProvider(token, completeIssuerUrl).get_client_token()
        unverifiedPayload = jwt.decode(authenticationToken, options={"verify_signature": False})
        headers = jwt.get_unverified_header(authenticationToken)
      except Exception as e:
        raise Exception("Unauthorized", f"Invalid Token format: {e}")

    if (unverifiedPayload is None):
      raise Exception("Unauthorized", "Invalid Token or Token not found")

    if (headers is None or 'kid' not in headers):
      raise Exception("Unauthorized", "No KID found in token")
    kid = headers['kid']

    if ('iss' not in unverifiedPayload['iss'] is None):
      raise Exception("Unauthorized", "No Issuer in token")
    issuer = unverifiedPayload['iss']

    # The issuer must either be exactly the Authress custom domain, or otherwise it must be a service client issuer for that domain.
    # * Service client tokens must have the sub and the client_id exactly match the clientId in the issuer, and the keys are only ever fetched from that client's jwks.
    # * The clientId is everything after the /v1/clients/ up until the next path separator, and the jwks url is constructed from it, so that any trailing parts of the issuer are never used.
    if issuer == completeIssuerUrl or issuer == f"{completeIssuerUrl}/":
      jwkKeyListUrl = f"{completeIssuerUrl}/.well-known/openid-configuration/jwks?kid={kid}&iss={sanitized_domain}"
    else:
      serviceClientIssuerPrefix = f"{completeIssuerUrl}/v1/clients/"
      if not issuer.startswith(serviceClientIssuerPrefix):
        raise Exception("Unauthorized", "Issuer does not match")
      clientId = issuer[len(serviceClientIssuerPrefix):].split('/')[0]
      if not clientId or clientId in ('.', '..') or clientId != unverifiedPayload.get('client_id') or clientId != unverifiedPayload.get('sub'):
        raise Exception("Unauthorized", "Service ID does not match token sub claim")
      jwkKeyListUrl = f"{serviceClientIssuerPrefix}{quote(clientId, safe='')}/.well-known/openid-configuration/jwks?kid={kid}&iss={sanitized_domain}"

    jwk = self.get_public_key(jwkKeyListUrl, kid)

    algorithm = resolve_algorithm(jwk)
    if not is_supported(algorithm, jwk):
      raise UnsupportedAlgorithmError(algorithm, jwk.get('kty'))

    if jwk.get('kty') == 'RSA':
      modulusBits = rsa_modulus_bits(jwk)
      if modulusBits < MINIMUM_RSA_MODULUS_BITS or modulusBits > MAXIMUM_RSA_MODULUS_BITS:
        raise Exception("Unauthorized", f"RSA key size {modulusBits} bits is outside {MINIMUM_RSA_MODULUS_BITS} to {MAXIMUM_RSA_MODULUS_BITS}")

    try:
      return jwt.decode(authenticationToken, jwt.api_jwk.PyJWK.from_dict(jwk, algorithm).key, algorithms=[algorithm], options = { 'verify_aud': False })
    except:
      raise Exception("Unauthorized", "Token is invalid")

  def get_public_key(self, jwkKeyListUrl, kid):
    hashKey = f"{jwkKeyListUrl}|{kid}"
    
    if hashKey in self.keyMap is not None:
      try:
        keyData = self.keyMap[hashKey]
        if datetime.now() < keyData["expiry"]:
          return keyData["key"]
      except:
        self.keyMap[hashKey] = None
  
    self.keyMap[hashKey] = {
      "key": self.get_key_uncached(jwkKeyListUrl, kid),
      "expiry": datetime.now() + timedelta(hours=1)
    }
    return self.keyMap[hashKey]["key"]

  def get_key_uncached(self, jwkKeyListUrl, kid):    
    version = self.package_version_provider.get_version()
    headers = {
      'User-Agent': f'Authress SDK; Python; {version};'
    }
    result = self.http_client.request_with_retries('GET', jwkKeyListUrl, headers=headers)

    try:
      jwks = json.loads(result.data)
    except ValueError:
      raise Exception("Unauthorized", "The JWKS could not be read")

    keys = jwks.get('keys') if isinstance(jwks, dict) else None
    # Authress adds new key types to the JWKS over time, so only the entry matching the kid is ever interpreted.
    for key in keys if isinstance(keys, list) else []:
      if isinstance(key, dict) and isinstance(key.get('kid'), str) and key['kid'] == kid:
        return key

    raise Exception("Unauthorized", "The Service Client Access Key is not valid yet or has been deleted. For new Access Keys just created, key validation is cached and can take up to 5 minutes before new keys can be used.")
