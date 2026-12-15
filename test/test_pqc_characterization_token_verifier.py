import json
import os
from types import SimpleNamespace
from urllib.parse import urlsplit

import pytest

from authress.api.token_verifier import TokenVerifier, UnsupportedAlgorithmError

with open(os.path.join(os.path.dirname(__file__), 'fixtures', 'pqc-fixtures.json')) as fixtureFile:
  fixtures = json.load(fixtureFile)

TOKEN_INVALID = ("Unauthorized", "Token is invalid")
ISSUER_MISMATCH = ("Unauthorized", "Issuer does not match")
KEY_NOT_FOUND = ("Unauthorized", "The Service Client Access Key is not valid yet or has been deleted. For new Access Keys just created, key validation is cached and can take up to 5 minutes before new keys can be used.")
SERVICE_ID_MISMATCH = ("Unauthorized", "Service ID does not match token sub claim")

ACCEPTED = "accepted"


def unsupported(algorithm, keyType):
  return ("Unauthorized", f"Unsupported algorithm '{algorithm or '(none)'}' for key type '{keyType}'")


class StubHttpClient(object):
  def __init__(self, jwksByUrl):
    self.jwksByUrl = jwksByUrl
    self.requestedUrls = []

  def request_with_retries(self, method, url, headers=None, **kwargs):
    assert method == 'GET'
    self.requestedUrls.append(url)
    urlWithoutQuery = url.split('?')[0]
    assert urlWithoutQuery in self.jwksByUrl, f"Unexpected JWKS url requested: {url}"
    return SimpleNamespace(data=json.dumps(self.jwksByUrl[urlWithoutQuery]).encode('utf-8'))


def verify_with_fixture_jwks(fixtureToken):
  jwks = fixtures['jwks'][fixtureToken['jwks']]
  isServiceClientJwks = fixtureToken['jwks'] == 'serviceClientJwks'
  jwksUrl = fixtures['jwksUrls']['serviceClient' if isServiceClientJwks else 'account']
  httpClient = StubHttpClient({jwksUrl: jwks})
  verifier = TokenVerifier(http_client=httpClient)
  return verifier, httpClient, verifier.verify_token(fixtures['customDomain'], fixtureToken['token'])


def assert_rejected_with(fixtureToken, expectedArgs):
  jwks = fixtures['jwks'][fixtureToken['jwks']]
  isServiceClientJwks = fixtureToken['jwks'] == 'serviceClientJwks'
  jwksUrl = fixtures['jwksUrls']['serviceClient' if isServiceClientJwks else 'account']
  verifier = TokenVerifier(http_client=StubHttpClient({jwksUrl: jwks}))
  with pytest.raises(Exception) as raised:
    verifier.verify_token(fixtures['customDomain'], fixtureToken['token'])
  assert raised.value.args == expectedArgs
  assert isinstance(raised.value, UnsupportedAlgorithmError) == expectedArgs[1].startswith('Unsupported algorithm')


ACCOUNT_TOKEN_OUTCOMES = [
  pytest.param('validEdDSA', ACCEPTED, id='validEdDSA-accepted'),
  pytest.param('validRS512With2048BitKey', unsupported('RS512', 'RSA'), id='[will change in phase 2] validRS512With2048BitKey-unsupported'),
  pytest.param('validRS512With4096BitKey', unsupported('RS512', 'RSA'), id='[will change in phase 2] validRS512With4096BitKey-unsupported'),
  pytest.param('validRS256With2048BitKey', unsupported('RS256', 'RSA'), id='[will change in phase 2] validRS256With2048BitKey-unsupported'),
  pytest.param('validES256', unsupported('ES256', 'EC'), id='validES256-unsupported'),
  pytest.param('validMlDsa44', unsupported('ML-DSA-44', 'AKP'), id='[will change in phase 4] validMlDsa44-unsupported'),
  pytest.param('validEdDSAWhenJwkHasNoAlg', ACCEPTED, id='validEdDSAWhenJwkHasNoAlg-accepted'),
  pytest.param('validRS512WhenJwkHasNoAlg', unsupported('RS512', 'RSA'), id='[will change in phase 2] validRS512WhenJwkHasNoAlg-unsupported-with-the-rsa-default'),
  pytest.param('validEdDSAWithAkpKeyInJwks', ACCEPTED, id='validEdDSAWithAkpKeyInJwks-accepted-because-only-the-matching-kid-is-parsed'),
  pytest.param('validEdDSAWithUnknownKeyTypeInJwks', ACCEPTED, id='validEdDSAWithUnknownKeyTypeInJwks-accepted-because-only-the-matching-kid-is-parsed'),
  pytest.param('validEdDSAWithNonStringJwkMembers', ACCEPTED, id='validEdDSAWithNonStringJwkMembers-accepted'),
  pytest.param('tamperedSignature', TOKEN_INVALID, id='tamperedSignature-rejected'),
  pytest.param('tamperedPayload', TOKEN_INVALID, id='tamperedPayload-rejected'),
  pytest.param('unknownKid', KEY_NOT_FOUND, id='unknownKid-rejected-with-key-not-found'),
  pytest.param('expired', TOKEN_INVALID, id='expired-rejected'),
  pytest.param('wrongIssuer', ISSUER_MISMATCH, id='wrongIssuer-rejected-before-fetching-keys'),
  pytest.param('headerAlgDiffersFromJwkAlg', TOKEN_INVALID, id='headerAlgDiffersFromJwkAlg-rejected-because-pyjwt-only-allows-the-jwk-algorithm'),
  pytest.param('headerAlgRS256ForRS512Key', unsupported('RS512', 'RSA'), id='[will change in phase 2] headerAlgRS256ForRS512Key-unsupported'),
  pytest.param('algNoneUnsigned', TOKEN_INVALID, id='algNoneUnsigned-rejected'),
  pytest.param('validES384', ACCEPTED, id='validES384-accepted'),
  pytest.param('validES512', ACCEPTED, id='validES512-accepted'),
  pytest.param('validES384WhenJwkHasNoAlg', ACCEPTED, id='validES384WhenJwkHasNoAlg-accepted-with-the-p384-default'),
  pytest.param('validES512WhenJwkHasNoAlg', ACCEPTED, id='validES512WhenJwkHasNoAlg-accepted-with-the-p521-default'),
  pytest.param('validMlDsa65', unsupported('ML-DSA-65', 'AKP'), id='[will change in phase 4] validMlDsa65-unsupported'),
  pytest.param('validMlDsa87', unsupported('ML-DSA-87', 'AKP'), id='[will change in phase 4] validMlDsa87-unsupported'),
  pytest.param('validRS512With1024BitKey', unsupported('RS512', 'RSA'), id='validRS512With1024BitKey-unsupported'),
  pytest.param('validRS512With3072BitKey', unsupported('RS512', 'RSA'), id='[will change in phase 2] validRS512With3072BitKey-unsupported'),
  pytest.param('validRS512With8192BitKey', unsupported('RS512', 'RSA'), id='[will change in phase 2] validRS512With8192BitKey-unsupported'),
  pytest.param('validRS512With8200BitKey', unsupported('RS512', 'RSA'), id='validRS512With8200BitKey-unsupported'),
  pytest.param('validRS256With3072BitKey', unsupported('RS256', 'RSA'), id='[will change in phase 2] validRS256With3072BitKey-unsupported'),
]


@pytest.mark.parametrize('tokenName,expectedOutcome', ACCOUNT_TOKEN_OUTCOMES)
def test_account_token_outcome(tokenName, expectedOutcome):
  fixtureToken = fixtures['tokens'][tokenName]
  if expectedOutcome == ACCEPTED:
    _, _, claims = verify_with_fixture_jwks(fixtureToken)
    assert 'sub' in claims
    assert claims['iss'] == fixtures['issuer']
  else:
    assert_rejected_with(fixtureToken, expectedOutcome)


def test_every_account_token_fixture_has_a_pinned_outcome():
  pinned = {param.values[0] for param in ACCOUNT_TOKEN_OUTCOMES}
  assert pinned == set(fixtures['tokens'].keys())


def test_valid_service_client_eddsa_token_is_accepted_using_the_client_scoped_jwks():
  fixtureToken = fixtures['serviceClientTokens']['validEdDSA']
  _, httpClient, claims = verify_with_fixture_jwks(fixtureToken)
  assert 'sub' in claims
  assert claims['sub'] == fixtures['clientId']
  assert claims['client_id'] == fixtures['clientId']
  assert claims['iss'] == fixtures['serviceClientIssuer']
  assert len(httpClient.requestedUrls) == 1
  requested = urlsplit(httpClient.requestedUrls[0])
  assert f"{requested.scheme}://{requested.netloc}{requested.path}" == fixtures['jwksUrls']['serviceClient']
  assert requested.query == f"kid={fixtureToken['kid']}&iss={fixtures['customDomain']}"


def test_service_client_token_with_sub_not_matching_issuer_client_id_is_rejected_before_fetching_keys():
  fixtureToken = fixtures['serviceClientTokens']['subDoesNotMatchIssuerClientId']
  httpClient = StubHttpClient({fixtures['jwksUrls']['serviceClient']: fixtures['jwks'][fixtureToken['jwks']]})
  verifier = TokenVerifier(http_client=httpClient)
  with pytest.raises(Exception) as raised:
    verifier.verify_token(fixtures['customDomain'], fixtureToken['token'])
  assert raised.value.args == SERVICE_ID_MISMATCH
  assert httpClient.requestedUrls == []


def test_valid_account_token_requests_the_account_jwks_with_kid_and_domain_query():
  fixtureToken = fixtures['tokens']['validEdDSA']
  _, httpClient, claims = verify_with_fixture_jwks(fixtureToken)
  assert 'sub' in claims
  assert len(httpClient.requestedUrls) == 1
  requested = urlsplit(httpClient.requestedUrls[0])
  assert f"{requested.scheme}://{requested.netloc}{requested.path}" == fixtures['jwksUrls']['account']
  assert requested.query == f"kid={fixtureToken['kid']}&iss={fixtures['customDomain']}"


def test_second_verification_of_the_same_kid_uses_the_instance_key_cache():
  fixtureToken = fixtures['tokens']['validEdDSA']
  verifier, httpClient, firstClaims = verify_with_fixture_jwks(fixtureToken)
  assert 'sub' in firstClaims
  secondClaims = verifier.verify_token(fixtures['customDomain'], fixtureToken['token'])
  assert 'sub' in secondClaims
  assert len(httpClient.requestedUrls) == 1


def test_none_token_is_rejected_as_unauthorized_without_fetching_keys():
  httpClient = StubHttpClient({})
  verifier = TokenVerifier(http_client=httpClient)
  with pytest.raises(Exception) as raised:
    verifier.verify_token(fixtures['customDomain'], None)
  assert raised.value.args == ("Unauthorized",)
  assert httpClient.requestedUrls == []


def test_custom_domain_with_scheme_and_trailing_slash_verifies_the_same_account_token():
  fixtureToken = fixtures['tokens']['validEdDSA']
  jwks = fixtures['jwks'][fixtureToken['jwks']]
  verifier = TokenVerifier(http_client=StubHttpClient({fixtures['jwksUrls']['account']: jwks}))
  claims = verifier.verify_token(f"https://{fixtures['customDomain']}/", fixtureToken['token'])
  assert 'sub' in claims


def verify_with_jwks_body(token, jwksBody):
  class RawStubHttpClient(object):
    def request_with_retries(self, method, url, headers=None, **kwargs):
      return SimpleNamespace(data=jwksBody if isinstance(jwksBody, bytes) else json.dumps(jwksBody).encode('utf-8'))
  return TokenVerifier(http_client=RawStubHttpClient()).verify_token(fixtures['customDomain'], token)


EDDSA_JWK = next(key for key in fixtures['jwks']['jwksAllWithAlg']['keys'] if key['kid'] == 'ed-1')


def test_jwks_entries_that_are_not_objects_or_have_a_non_string_kid_are_ignored():
  claims = verify_with_jwks_body(fixtures['tokens']['validEdDSA']['token'], {'keys': [None, 'not-a-key', {'kid': ['ed-1'], 'kty': 'OKP'}, EDDSA_JWK]})
  assert claims['sub'] == 'user_fixture'


def test_matching_key_whose_declared_alg_does_not_fit_its_key_type_is_unsupported():
  with pytest.raises(UnsupportedAlgorithmError) as raised:
    verify_with_jwks_body(fixtures['tokens']['validEdDSA']['token'], {'keys': [{**EDDSA_JWK, 'alg': 'RS512'}]})
  assert raised.value.args == unsupported('RS512', 'OKP')
  assert raised.value.algorithm == 'RS512'


def test_matching_key_with_an_unknown_key_type_and_no_alg_is_unsupported():
  with pytest.raises(UnsupportedAlgorithmError) as raised:
    verify_with_jwks_body(fixtures['tokens']['validEdDSA']['token'], {'keys': [{'kid': 'ed-1', 'kty': 'XYZ'}]})
  assert raised.value.algorithm is None


def test_jwks_response_without_a_keys_array_is_the_key_not_being_found():
  with pytest.raises(Exception) as raised:
    verify_with_jwks_body(fixtures['tokens']['validEdDSA']['token'], {'keys': 'nope'})
  assert raised.value.args == KEY_NOT_FOUND


def test_jwks_body_that_is_not_json_is_rejected_as_unauthorized():
  with pytest.raises(Exception) as raised:
    verify_with_jwks_body(fixtures['tokens']['validEdDSA']['token'], b'<html>')
  assert raised.value.args == ("Unauthorized", "The JWKS could not be read")


def test_ec_key_whose_declared_alg_does_not_match_its_curve_is_unsupported():
  es384Key = next(key for key in fixtures['jwks']['jwksEcWithAlg']['keys'] if key['kid'] == 'es384-1')
  with pytest.raises(UnsupportedAlgorithmError) as raised:
    verify_with_jwks_body(fixtures['tokens']['validES384']['token'], {'keys': [{**es384Key, 'alg': 'ES512'}]})
  assert raised.value.args == unsupported('ES512', 'EC')


def test_p256_key_without_an_alg_is_unsupported_because_p256_has_no_default():
  es256Key = {key: value for key, value in next(k for k in fixtures['jwks']['jwksAllWithAlg']['keys'] if k['kid'] == 'es256-1').items() if key != 'alg'}
  with pytest.raises(UnsupportedAlgorithmError) as raised:
    verify_with_jwks_body(fixtures['tokens']['validES256']['token'], {'keys': [es256Key]})
  assert raised.value.algorithm is None
