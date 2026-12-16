# coding: utf-8

import unittest

from authress.models.client_access_key import ClientAccessKey


class TestClientAccessKeyAlgorithm(unittest.TestCase):
    def test_from_dict_reads_algorithm_and_public_key(self):
        key = ClientAccessKey.from_dict({"publicKey": "MCowBQYDK2VwAyEA", "algorithm": "RS512"})
        self.assertEqual(key.algorithm, "RS512")
        self.assertEqual(key.public_key, "MCowBQYDK2VwAyEA")

    def test_to_dict_includes_algorithm_and_public_key_when_set(self):
        key = ClientAccessKey(public_key="MCowBQYDK2VwAyEA", algorithm="EdDSA")
        self.assertEqual(key.to_dict(), {"publicKey": "MCowBQYDK2VwAyEA", "algorithm": "EdDSA"})

    def test_to_dict_omits_algorithm_and_public_key_when_unset(self):
        self.assertEqual(ClientAccessKey().to_dict(), {})

    def test_to_dict_omits_algorithm_and_public_key_absent_from_the_api_response(self):
        key = ClientAccessKey.from_dict({"keyId": "abcd"})
        self.assertEqual(key.to_dict(), {})

    def test_algorithm_outside_known_values_is_accepted(self):
        key = ClientAccessKey(algorithm="ML-DSA-44")
        self.assertEqual(key.algorithm, "ML-DSA-44")
        self.assertEqual(ClientAccessKey.from_dict({"algorithm": "ML-DSA-44"}).algorithm, "ML-DSA-44")

    def test_rsa_4096_sized_public_key_is_accepted(self):
        key = ClientAccessKey(public_key="A" * 736)
        self.assertEqual(len(key.public_key), 736)

    def test_public_key_at_the_2048_limit_is_accepted(self):
        self.assertEqual(len(ClientAccessKey(public_key="A" * 2048).public_key), 2048)

    def test_public_key_over_2048_chars_is_rejected(self):
        with self.assertRaises(ValueError):
            ClientAccessKey(public_key="A" * 2049)


if __name__ == '__main__':
    unittest.main()
