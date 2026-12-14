import base64
import json
import os

import jwt
import pytest

from authress.utils import ServiceClientTokenProvider

with open(os.path.join(os.path.dirname(__file__), 'fixtures', 'pqc-fixtures.json')) as fixtureFile:
  fixtures = json.load(fixtureFile)

accessKeyFixture = fixtures['serviceClientAccessKey']
publicKey = jwt.api_jwk.PyJWK.from_dict(accessKeyFixture['publicJwk']).key
apiUrl = fixtures['issuer']


def decode_verified(token):
  return jwt.decode(token, publicKey, algorithms=['EdDSA'], audience=accessKeyFixture['audience'])


def test_token_header_uses_eddsa_and_the_access_key_id_as_kid():
  token = ServiceClientTokenProvider(accessKeyFixture['accessKey'], apiUrl).get_client_token()
  assert token is not None
  header = jwt.get_unverified_header(token)
  assert header['alg'] == 'EdDSA'
  assert header['kid'] == accessKeyFixture['keyId']


def test_token_payload_identifies_the_service_client_for_the_custom_domain_issuer():
  token = ServiceClientTokenProvider(accessKeyFixture['accessKey'], apiUrl).get_client_token()
  assert token is not None
  payload = jwt.decode(token, options={"verify_signature": False})
  assert payload['iss'] == fixtures['serviceClientIssuer']
  assert payload['sub'] == accessKeyFixture['clientId']
  assert payload['client_id'] == accessKeyFixture['clientId']
  assert payload['aud'] == accessKeyFixture['audience']
  assert payload['scopes'] == 'openId'


def test_token_issuer_defaults_to_the_account_api_origin_when_no_api_url_is_given():
  token = ServiceClientTokenProvider(accessKeyFixture['accessKey']).get_client_token()
  assert token is not None
  payload = jwt.decode(token, options={"verify_signature": False})
  assert payload['iss'] == f"https://{accessKeyFixture['accountId']}.api.authress.io/v1/clients/{accessKeyFixture['clientId']}"


def test_token_issuer_defaults_to_the_account_api_origin_when_api_url_is_an_authress_io_host():
  token = ServiceClientTokenProvider(accessKeyFixture['accessKey'], 'https://custom.api.authress.io/').get_client_token()
  assert token is not None
  payload = jwt.decode(token, options={"verify_signature": False})
  assert payload['iss'] == f"https://{accessKeyFixture['accountId']}.api.authress.io/v1/clients/{accessKeyFixture['clientId']}"


def test_token_signature_verifies_against_the_fixture_public_jwk():
  token = ServiceClientTokenProvider(accessKeyFixture['accessKey'], apiUrl).get_client_token()
  assert token is not None
  payload = decode_verified(token)
  assert payload['sub'] == accessKeyFixture['clientId']


def test_token_signature_does_not_verify_after_tampering_with_the_payload():
  token = ServiceClientTokenProvider(accessKeyFixture['accessKey'], apiUrl).get_client_token()
  assert token is not None
  header, _, signature = token.split('.')
  forgedPayload = base64.urlsafe_b64encode(json.dumps({'sub': 'someone_else'}).encode('utf-8')).rstrip(b'=').decode('utf-8')
  with pytest.raises(jwt.InvalidTokenError):
    decode_verified(f"{header}.{forgedPayload}.{signature}")


def test_token_is_cached_and_reused_on_the_second_call_while_it_is_valid_for_more_than_an_hour():
  provider = ServiceClientTokenProvider(accessKeyFixture['accessKey'], apiUrl)
  firstToken = provider.get_client_token()
  assert firstToken is not None
  secondToken = provider.get_client_token()
  assert secondToken == firstToken
  assert provider.token == firstToken


def test_token_expires_in_about_one_day():
  token = ServiceClientTokenProvider(accessKeyFixture['accessKey'], apiUrl).get_client_token()
  assert token is not None
  payload = jwt.decode(token, options={"verify_signature": False})
  assert payload['exp'] - payload['iat'] == 86400


def test_empty_access_key_produces_no_token():
  assert ServiceClientTokenProvider('', apiUrl).get_client_token() is None


def test_access_key_with_too_few_segments_fails_at_construction_with_index_error():
  with pytest.raises(IndexError):
    ServiceClientTokenProvider('not-an-access-key', apiUrl)


def test_access_key_with_unparseable_private_key_fails_at_token_creation_without_a_token_being_cached():
  malformedKey = f"{accessKeyFixture['clientId']}.{accessKeyFixture['keyId']}.{accessKeyFixture['accountId']}.bm90LWEta2V5"
  provider = ServiceClientTokenProvider(malformedKey, apiUrl)
  with pytest.raises(Exception):
    provider.get_client_token()
  assert provider.token is None
