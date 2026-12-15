import json
import os
from types import SimpleNamespace
from urllib.parse import urlsplit

import pytest

from authress.api.token_verifier import TokenVerifier

with open(os.path.join(os.path.dirname(__file__), 'fixtures', 'pqc-fixtures.json')) as fixtureFile:
  fixtures = json.load(fixtureFile)

TOKEN_INVALID = ("Unauthorized", "Token is invalid")
ISSUER_MISMATCH = ("Unauthorized", "Issuer does not match")
KEY_NOT_FOUND = ("Unauthorized", "The Service Client Access Key is not valid yet or has been deleted. For new Access Keys just created, key validation is cached and can take up to 5 minutes before new keys can be used.")
SERVICE_ID_MISMATCH = ("Unauthorized", "Service ID does not match token sub claim")

ACCEPTED = "accepted"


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


ACCOUNT_TOKEN_OUTCOMES = [
  pytest.param('validEdDSA', ACCEPTED, id='validEdDSA-accepted'),
  pytest.param('validRS512With2048BitKey', TOKEN_INVALID, id='[will change in phase 1] validRS512With2048BitKey-rejected-because-only-EdDSA-is-allowed'),
  pytest.param('validRS512With4096BitKey', TOKEN_INVALID, id='[will change in phase 1] validRS512With4096BitKey-rejected-because-only-EdDSA-is-allowed'),
  pytest.param('validRS256With2048BitKey', TOKEN_INVALID, id='[will change in phase 1] validRS256With2048BitKey-rejected-because-only-EdDSA-is-allowed'),
  pytest.param('validES256', TOKEN_INVALID, id='validES256-rejected'),
  pytest.param('validMlDsa44', TOKEN_INVALID, id='[will change in phase 1] validMlDsa44-rejected-with-generic-invalid-token-instead-of-unsupported-algorithm'),
  pytest.param('validEdDSAWhenJwkHasNoAlg', ACCEPTED, id='validEdDSAWhenJwkHasNoAlg-accepted'),
  pytest.param('validRS512WhenJwkHasNoAlg', TOKEN_INVALID, id='[will change in phase 1] validRS512WhenJwkHasNoAlg-rejected-because-only-EdDSA-is-allowed'),
  pytest.param('validEdDSAWithAkpKeyInJwks', ACCEPTED, id='validEdDSAWithAkpKeyInJwks-accepted-because-only-the-matching-kid-is-parsed'),
  pytest.param('validEdDSAWithUnknownKeyTypeInJwks', ACCEPTED, id='validEdDSAWithUnknownKeyTypeInJwks-accepted-because-only-the-matching-kid-is-parsed'),
  pytest.param('validEdDSAWithNonStringJwkMembers', ACCEPTED, id='validEdDSAWithNonStringJwkMembers-accepted'),
  pytest.param('tamperedSignature', TOKEN_INVALID, id='tamperedSignature-rejected'),
  pytest.param('tamperedPayload', TOKEN_INVALID, id='tamperedPayload-rejected'),
  pytest.param('unknownKid', KEY_NOT_FOUND, id='unknownKid-rejected-with-key-not-found'),
  pytest.param('expired', TOKEN_INVALID, id='expired-rejected'),
  pytest.param('wrongIssuer', ISSUER_MISMATCH, id='wrongIssuer-rejected-before-fetching-keys'),
  pytest.param('headerAlgDiffersFromJwkAlg', TOKEN_INVALID, id='[will change in phase 1] headerAlgDiffersFromJwkAlg-rejected-only-because-RS512-is-not-in-the-fixed-allow-list'),
  pytest.param('headerAlgRS256ForRS512Key', TOKEN_INVALID, id='[will change in phase 1] headerAlgRS256ForRS512Key-rejected-only-because-RS256-is-not-in-the-fixed-allow-list'),
  pytest.param('algNoneUnsigned', TOKEN_INVALID, id='algNoneUnsigned-rejected'),
  pytest.param('validES384', TOKEN_INVALID, id='[will change in phase 1] validES384-rejected-because-only-EdDSA-is-allowed'),
  pytest.param('validES512', TOKEN_INVALID, id='[will change in phase 1] validES512-rejected-because-only-EdDSA-is-allowed'),
  pytest.param('validES384WhenJwkHasNoAlg', TOKEN_INVALID, id='[will change in phase 1] validES384WhenJwkHasNoAlg-rejected-because-only-EdDSA-is-allowed'),
  pytest.param('validES512WhenJwkHasNoAlg', TOKEN_INVALID, id='[will change in phase 1] validES512WhenJwkHasNoAlg-rejected-because-only-EdDSA-is-allowed'),
  pytest.param('validMlDsa65', TOKEN_INVALID, id='[will change in phase 1] validMlDsa65-rejected-with-generic-invalid-token-instead-of-unsupported-algorithm'),
  pytest.param('validMlDsa87', TOKEN_INVALID, id='[will change in phase 1] validMlDsa87-rejected-with-generic-invalid-token-instead-of-unsupported-algorithm'),
  pytest.param('validRS512With1024BitKey', TOKEN_INVALID, id='validRS512With1024BitKey-rejected-because-only-EdDSA-is-allowed'),
  pytest.param('validRS512With3072BitKey', TOKEN_INVALID, id='[will change in phase 1] validRS512With3072BitKey-rejected-because-only-EdDSA-is-allowed'),
  pytest.param('validRS512With8192BitKey', TOKEN_INVALID, id='[will change in phase 1] validRS512With8192BitKey-rejected-because-only-EdDSA-is-allowed'),
  pytest.param('validRS512With8200BitKey', TOKEN_INVALID, id='validRS512With8200BitKey-rejected-because-only-EdDSA-is-allowed'),
  pytest.param('validRS256With3072BitKey', TOKEN_INVALID, id='[will change in phase 1] validRS256With3072BitKey-rejected-because-only-EdDSA-is-allowed'),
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
