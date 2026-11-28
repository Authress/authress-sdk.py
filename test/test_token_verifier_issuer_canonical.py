from __future__ import absolute_import

import base64
import time
import unittest.mock

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from urllib3.util import parse_url

from authress.api import token_verifier

custom_domain = 'authress.token-validation.test'
client_id = 'client_abc'

signing_key = Ed25519PrivateKey.generate()
public_key_bytes = signing_key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
public_jwk = {
  'alg': 'EdDSA', 'kty': 'OKP', 'crv': 'Ed25519',
  'x': base64.urlsafe_b64encode(public_key_bytes).rstrip(b'=').decode()
}

def verify_outcome(issuer_path, sub, kid, userinfo='', client_id_claim='<sub>'):
  issuer = f'https://{userinfo}{custom_domain}{issuer_path}'
  payload = { 'iss': issuer, 'sub': sub, 'exp': int(time.time()) + 3600 }
  if client_id_claim is not None:
    payload['client_id'] = sub if client_id_claim == '<sub>' else client_id_claim
  token = jwt.encode(payload, signing_key, algorithm='EdDSA', headers={ 'kid': kid })

  verifier = token_verifier.TokenVerifier()
  verifier.get_key_uncached = unittest.mock.MagicMock(return_value={ **public_jwk, 'kid': kid })
  try:
    return 'accepted', verifier.verify_token(f'https://{custom_domain}', token), verifier.get_key_uncached
  except Exception as error:
    return 'rejected', error, verifier.get_key_uncached

cases = [
  pytest.param('', 'user_alice', '<sub>', 'accepted', id='issuer with no path'),
  pytest.param('/', 'user_alice', '<sub>', 'accepted', id='issuer with only a trailing slash'),
  pytest.param(f'/v1/clients/{client_id}', client_id, '<sub>', 'accepted', id='service client token with its own sub'),
  pytest.param(f'/v1/clients/{client_id}/', client_id, '<sub>', 'accepted', id='service client with trailing slash and its own sub'),
  pytest.param(f'/v1/clients/{client_id}/extra', client_id, '<sub>', 'accepted', id='service client with trailing parts after the client id and its own sub'),
  pytest.param(f'/v1/clients/{client_id}', 'user_alice', client_id, 'rejected', id='service client token claiming another sub'),
  pytest.param(f'/v1/clients/{client_id}', 'user_alice', '<sub>', 'rejected', id='service client token claiming another sub and client_id'),
  pytest.param(f'/v1/clients/{client_id}', client_id, 'client_other', 'rejected', id='service client token with a different client_id'),
  pytest.param(f'/v1/clients/{client_id}', client_id, None, 'rejected', id='service client token without a client_id'),
  pytest.param(f'/v1/clients/{client_id}/extra', 'user_alice', '<sub>', 'rejected', id='service client with trailing parts claiming another sub'),
  pytest.param(f'/V1/clients/{client_id}', 'user_alice', '<sub>', 'rejected', id='uppercase version segment'),
  pytest.param(f'/v1/Clients/{client_id}', 'user_alice', '<sub>', 'rejected', id='uppercase clients segment'),
  pytest.param(f'/v10/clients/{client_id}', 'user_alice', '<sub>', 'rejected', id='other version segment'),
  pytest.param('/tenant/custom', 'user_alice', '<sub>', 'rejected', id='issuer with an arbitrary non-client path'),
  pytest.param(f'/tenant/v1/clients/{client_id}', 'user_alice', '<sub>', 'rejected', id='client path nested below another prefix'),
  pytest.param('/v1/clients/', '', '<sub>', 'rejected', id='empty client id'),
  pytest.param(f'/v1/clients//{client_id}', client_id, '<sub>', 'rejected', id='empty client id followed by more path'),
  pytest.param('/v1/clients/.', '.', '<sub>', 'rejected', id='dot segment as the client id'),
  pytest.param('/v1/clients/..', '..', '<sub>', 'rejected', id='parent segment as the client id'),
  pytest.param(f'//v1/clients/{client_id}', client_id, '<sub>', 'rejected', id='double slash before the client path'),
  pytest.param('//', 'user_alice', '<sub>', 'rejected', id='double trailing slash on the top level issuer'),
  pytest.param('?', 'user_alice', '<sub>', 'rejected', id='query appended to the top level issuer'),
]

@pytest.mark.parametrize('issuer_path,sub,client_id_claim,expected', cases)
def test_issuer_canonical_form(issuer_path, sub, client_id_claim, expected):
  outcome, _, get_key_uncached = verify_outcome(issuer_path, sub, 'kid-case', client_id_claim=client_id_claim)
  assert outcome == expected
  if expected == 'rejected':
    get_key_uncached.assert_not_called()

def test_issuer_with_userinfo_is_rejected_without_fetching_keys():
  outcome, _, get_key_uncached = verify_outcome(f'/v1/clients/{client_id}', client_id, 'kid-userinfo', userinfo='user@')
  assert outcome == 'rejected'
  get_key_uncached.assert_not_called()

def test_jwks_is_fetched_from_the_top_level_issuer_for_a_top_level_issuer():
  outcome, _, get_key_uncached = verify_outcome('/', 'user_alice', 'kid-top-level')
  assert outcome == 'accepted'
  assert parse_url(get_key_uncached.call_args[0][0]).path == '/.well-known/openid-configuration/jwks'

def test_jwks_is_fetched_from_the_client_path_and_never_from_trailing_parts_of_the_issuer():
  outcome, _, get_key_uncached = verify_outcome(f'/v1/clients/{client_id}/extra/', client_id, 'kid-mechanism')
  assert outcome == 'accepted'
  assert parse_url(get_key_uncached.call_args[0][0]).path == f'/v1/clients/{client_id}/.well-known/openid-configuration/jwks'

def test_jwks_is_fetched_with_the_client_id_url_encoded_so_that_encoded_client_ids_cannot_resolve_to_a_different_client():
  encoded_client_id = '%63lient_abc'
  outcome, _, get_key_uncached = verify_outcome(f'/v1/clients/{encoded_client_id}', encoded_client_id, 'kid-encoded')
  assert outcome == 'accepted'
  assert parse_url(get_key_uncached.call_args[0][0]).path == '/v1/clients/%2563lient_abc/.well-known/openid-configuration/jwks'
