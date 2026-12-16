# coding: utf-8

import unittest.mock

from authress.api.service_clients_api import ServiceClientsApi
from authress.http_client import HttpClient
from authress.models.client_access_key import ClientAccessKey

created_key_json = b'{"clientId":"sc_fixture","keyId":"abcd","algorithm":"EdDSA","accessKey":"fixture-access-key"}'


class FakeResponse:
    status = 201
    data = created_key_json

    def getheader(self, name, default=None):
        return {'content-type': 'application/json'}.get(name.lower(), default)

    def getheaders(self):
        return {'content-type': 'application/json'}


class TestRequestAccessKey(unittest.TestCase):
    def setUp(self):
        self.http_client = HttpClient(host='https://authress.token-validation.test')
        self.http_client.rest_client.post_request = unittest.mock.MagicMock(return_value=FakeResponse())
        self.api = ServiceClientsApi(self.http_client)

    def test_posts_the_public_key_and_algorithm_as_the_json_body(self):
        self.api.request_access_key('sc_fixture', ClientAccessKey(public_key='MCowBQYDK2VwAyEA', algorithm='RS512'))

        post_request = self.http_client.rest_client.post_request
        post_request.assert_called_once()
        self.assertEqual(post_request.call_args.args[0], 'https://authress.token-validation.test/v1/clients/sc_fixture/access-keys')
        self.assertEqual(post_request.call_args.kwargs['body'], {"publicKey": "MCowBQYDK2VwAyEA", "algorithm": "RS512"})
        self.assertEqual(post_request.call_args.kwargs['headers']['Content-Type'], 'application/json')

    def test_sends_no_body_and_no_content_type_when_no_client_access_key_is_given(self):
        self.api.request_access_key('sc_fixture')

        post_request = self.http_client.rest_client.post_request
        self.assertEqual(post_request.call_args.args[0], 'https://authress.token-validation.test/v1/clients/sc_fixture/access-keys')
        self.assertIsNone(post_request.call_args.kwargs['body'])
        self.assertNotIn('Content-Type', post_request.call_args.kwargs['headers'])

    def test_201_response_deserializes_the_algorithm(self):
        key = self.api.request_access_key('sc_fixture')

        self.assertEqual(key.algorithm, 'EdDSA')
        self.assertEqual(key.key_id, 'abcd')
        self.assertEqual(key.access_key, 'fixture-access-key')
