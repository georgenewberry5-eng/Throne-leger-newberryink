import base64
import hashlib
import hmac
import time
import unittest

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from zerohash_verify import verify_zerohash_webhook


class ZeroHashWebhookVerificationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.private_key = rsa.generate_private_key(
            public_exponent=65537,
            key_size=2048,
        )
        cls.public_key_pem = cls.private_key.public_key().public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )

    def _timestamp(self, offset_ms=0):
        return str(int(time.time() * 1000) + offset_ms)

    def _hmac_headers(self, body, timestamp):
        message = body + timestamp.encode("ascii")
        signature = hmac.new(b"webhook-secret", message, hashlib.sha256).digest()
        return {
            "x-zh-hook-timestamp": timestamp,
            "x-zh-hook-signature": base64.b64encode(signature).decode("ascii"),
        }

    def _rsa_headers(self, body, timestamp):
        message = body + timestamp.encode("ascii")
        signature = self.private_key.sign(
            message,
            padding.PKCS1v15(),
            hashes.SHA256(),
        )
        return {
            "x-zh-hook-timestamp": timestamp,
            "x-zh-hook-rsa-signature": base64.b64encode(signature).decode("ascii"),
        }

    def test_valid_hmac_signature(self):
        body = b'{"status":"settled"}'
        timestamp = self._timestamp()
        self.assertTrue(
            verify_zerohash_webhook(
                body,
                self._hmac_headers(body, timestamp),
                hmac_secret="webhook-secret",
            )
        )

    def test_valid_rsa_signature(self):
        body = b'{"status":"settled"}'
        timestamp = self._timestamp()
        self.assertTrue(
            verify_zerohash_webhook(
                body,
                self._rsa_headers(body, timestamp),
                rsa_public_key_pem=self.public_key_pem,
            )
        )

    def test_hmac_fallback_when_rsa_signature_is_absent(self):
        body = b"{}"
        timestamp = self._timestamp()
        self.assertTrue(
            verify_zerohash_webhook(
                body,
                self._hmac_headers(body, timestamp),
                hmac_secret="webhook-secret",
                rsa_public_key_pem=self.public_key_pem,
            )
        )

    def test_header_names_are_case_insensitive(self):
        body = b'{"status":"settled"}'
        timestamp = self._timestamp()
        headers = self._hmac_headers(body, timestamp)
        headers = {key.title(): value for key, value in headers.items()}
        self.assertTrue(
            verify_zerohash_webhook(
                body,
                headers,
                hmac_secret="webhook-secret",
            )
        )

    def test_altered_raw_body_is_rejected(self):
        body = b'{"status":"settled"}'
        timestamp = self._timestamp()
        self.assertFalse(
            verify_zerohash_webhook(
                body + b" ",
                self._hmac_headers(body, timestamp),
                hmac_secret="webhook-secret",
            )
        )

    def test_stale_and_future_timestamps_are_rejected(self):
        body = b"{}"
        for offset_ms in (-301_000, 301_000):
            with self.subTest(offset_ms=offset_ms):
                timestamp = self._timestamp(offset_ms)
                self.assertFalse(
                    verify_zerohash_webhook(
                        body,
                        self._hmac_headers(body, timestamp),
                        hmac_secret="webhook-secret",
                    )
                )

    def test_invalid_rsa_does_not_downgrade_to_valid_hmac(self):
        body = b"{}"
        timestamp = self._timestamp()
        headers = self._hmac_headers(body, timestamp)
        headers["x-zh-hook-rsa-signature"] = base64.b64encode(
            b"invalid signature"
        ).decode("ascii")
        self.assertFalse(
            verify_zerohash_webhook(
                body,
                headers,
                hmac_secret="webhook-secret",
                rsa_public_key_pem=self.public_key_pem,
            )
        )

    def test_missing_or_malformed_timestamp_is_rejected(self):
        body = b"{}"
        self.assertFalse(
            verify_zerohash_webhook(
                body,
                {"x-zh-hook-signature": "signature"},
                hmac_secret="webhook-secret",
            )
        )
        headers = self._hmac_headers(body, self._timestamp())
        headers["x-zh-hook-timestamp"] = "not-a-timestamp"
        self.assertFalse(
            verify_zerohash_webhook(
                body,
                headers,
                hmac_secret="webhook-secret",
            )
        )

    def test_duplicate_case_insensitive_headers_are_rejected(self):
        self.assertFalse(
            verify_zerohash_webhook(
                b"{}",
                {
                    "X-Zh-Hook-Timestamp": self._timestamp(),
                    "x-zh-hook-timestamp": self._timestamp(),
                },
                hmac_secret="webhook-secret",
            )
        )

    def test_missing_signature_is_rejected(self):
        self.assertFalse(
            verify_zerohash_webhook(
                b"{}",
                {"x-zh-hook-timestamp": self._timestamp()},
                hmac_secret="webhook-secret",
            )
        )

    def test_invalid_public_key_is_reported(self):
        body = b"{}"
        timestamp = self._timestamp()
        with self.assertRaises(ValueError):
            verify_zerohash_webhook(
                body,
                self._rsa_headers(body, timestamp),
                rsa_public_key_pem="not a PEM key",
            )


if __name__ == "__main__":
    unittest.main()
