# coding: utf-8

import datetime
import unittest.mock

from authress.api.service_clients_api import ServiceClientsApi
from authress.http_client import HttpClient
from authress.models.client_access_key import ClientAccessKey

REQUEST_URL = 'https://authress.token-validation.test/v1/clients/sc_fixture/access-keys'

full_key_json = (
    b'{"keyId":"abcd","clientId":"sc_fixture","publicKey":"MCowBQYDK2VwAyEA","algorithm":"EdDSA",'
    b'"generationDate":"2024-01-15T12:00:00.000Z","clientSecret":"secret","accessKey":"sc_fixture.abcd.acc_fixture.key"}'
)


class FakeResponse:
    status = 201

    def __init__(self, data):
        self.data = data

    def getheader(self, name, default=None):
        return {'content-type': 'application/links+json'}.get(name.lower(), default)

    def getheaders(self):
        return {'content-type': 'application/links+json'}


class TestRequestAccessKey(unittest.TestCase):
    def setUp(self):
        self.http_client = HttpClient(host='https://authress.token-validation.test')
        self.post_request = unittest.mock.MagicMock(return_value=FakeResponse(full_key_json))
        self.http_client.rest_client.post_request = self.post_request
        self.api = ServiceClientsApi(self.http_client)

    def test_posts_the_public_key_and_algorithm_as_the_json_body(self):
        self.api.request_access_key('sc_fixture', ClientAccessKey(public_key='MCowBQYDK2VwAyEA', algorithm='RS512'))

        self.post_request.assert_called_once()
        self.assertEqual(self.post_request.call_args.args[0], REQUEST_URL)
        self.assertEqual(self.post_request.call_args.kwargs['headers']['Content-Type'], 'application/json')
        self.assertEqual(self.post_request.call_args.kwargs['body'], {"publicKey": "MCowBQYDK2VwAyEA", "algorithm": "RS512"})

    def test_never_sends_read_only_properties(self):
        self.api.request_access_key('sc_fixture', ClientAccessKey(
            key_id='abcd', client_id='sc_fixture', generation_date='2024-01-15T12:00:00.000Z',
            client_secret='secret', access_key='x', public_key='MCowBQYDK2VwAyEA'))

        self.assertEqual(self.post_request.call_args.kwargs['body'], {"publicKey": "MCowBQYDK2VwAyEA"})

    def test_sends_no_body_when_no_client_access_key_is_given(self):
        self.api.request_access_key('sc_fixture')

        self.assertEqual(self.post_request.call_args.args[0], REQUEST_URL)
        self.assertIsNone(self.post_request.call_args.kwargs['body'])

    def test_201_response_exposes_all_seven_properties(self):
        key = self.api.request_access_key('sc_fixture')

        self.assertEqual(key.key_id, 'abcd')
        self.assertEqual(key.client_id, 'sc_fixture')
        self.assertEqual(key.public_key, 'MCowBQYDK2VwAyEA')
        self.assertEqual(key.algorithm, 'EdDSA')
        self.assertEqual(key.generation_date, datetime.datetime(2024, 1, 15, 12, 0, 0, tzinfo=datetime.timezone.utc))
        self.assertEqual(key.client_secret, 'secret')
        self.assertEqual(key.access_key, 'sc_fixture.abcd.acc_fixture.key')

    def test_201_response_with_only_a_key_id_leaves_every_other_property_unset(self):
        self.post_request.return_value = FakeResponse(b'{"keyId":"abcd"}')

        key = self.api.request_access_key('sc_fixture')

        self.assertEqual(key.key_id, 'abcd')
        for unset in (key.client_id, key.public_key, key.algorithm, key.generation_date, key.client_secret, key.access_key):
            self.assertIsNone(unset)
