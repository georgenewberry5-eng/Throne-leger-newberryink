"""Verify Zero Hash webhook signatures and timestamp freshness."""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import re
import time
from collections.abc import Mapping

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa


_TIMESTAMP_PATTERN = re.compile(r"[0-9]{1,16}\Z")


def _decode_signature(value: str) -> bytes | None:
    try:
        return base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError):
        return None


def _verify_rsa(
    message: bytes,
    signature: str,
    public_key_pem: str | bytes,
) -> bool:
    signature_bytes = _decode_signature(signature)
    if not signature_bytes:
        return False

    key_data = (
        public_key_pem.encode("utf-8")
        if isinstance(public_key_pem, str)
        else public_key_pem
    )
    public_key = serialization.load_pem_public_key(key_data)
    if not isinstance(public_key, rsa.RSAPublicKey):
        raise ValueError("Webhook public key must be an RSA public key.")

    try:
        public_key.verify(
            signature_bytes,
            message,
            padding.PKCS1v15(),
            hashes.SHA256(),
        )
    except InvalidSignature:
        return False
    return True


def _verify_hmac(
    message: bytes,
    signature: str,
    secret: str | bytes,
) -> bool:
    signature_bytes = _decode_signature(signature)
    if not signature_bytes:
        return False

    secret_bytes = secret.encode("utf-8") if isinstance(secret, str) else secret
    if not secret_bytes:
        raise ValueError("Webhook HMAC secret must not be empty.")

    expected = hmac.new(secret_bytes, message, hashlib.sha256).digest()
    return hmac.compare_digest(signature_bytes, expected)


def verify_zerohash_webhook(
    raw_body: bytes,
    headers: Mapping[str, str],
    *,
    hmac_secret: str | bytes | None = None,
    rsa_public_key_pem: str | bytes | None = None,
    max_age_seconds: int = 300,
) -> bool:
    """Verify a signature over the exact raw body followed by the millisecond timestamp.

    RSA-SHA256 (PKCS#1 v1.5) is preferred when both its signature and public key
    are supplied. HMAC-SHA256 is used when RSA verification is not configured.
    """
    if not isinstance(max_age_seconds, int) or isinstance(max_age_seconds, bool):
        raise ValueError("max_age_seconds must be a non-negative integer.")
    if max_age_seconds < 0:
        raise ValueError("max_age_seconds must be a non-negative integer.")
    if not isinstance(raw_body, bytes) or not isinstance(headers, Mapping):
        return False

    normalized_headers = {}
    for key, value in headers.items():
        if not isinstance(key, str) or not isinstance(value, str):
            return False
        normalized_key = key.lower()
        if normalized_key in normalized_headers:
            return False
        normalized_headers[normalized_key] = value

    timestamp = normalized_headers.get("x-zh-hook-timestamp")
    if not timestamp or not _TIMESTAMP_PATTERN.fullmatch(timestamp):
        return False

    timestamp_ms = int(timestamp)
    now_ms = int(time.time() * 1000)
    if abs(now_ms - timestamp_ms) > max_age_seconds * 1000:
        return False

    message = raw_body + timestamp.encode("ascii")

    rsa_signature = normalized_headers.get("x-zh-hook-rsa-signature")
    if rsa_signature and rsa_public_key_pem:
        return _verify_rsa(message, rsa_signature, rsa_public_key_pem)

    hmac_signature = normalized_headers.get("x-zh-hook-signature")
    if hmac_signature and hmac_secret is not None:
        return _verify_hmac(message, hmac_signature, hmac_secret)
    return False
