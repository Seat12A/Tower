"""Session tokens, at-rest encryption of second-factor secrets and keyed IP hashes.

``cryptography`` is imported lazily (only TOTP enrolment and verification need it)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets

from tower.core.domain import error_codes as ec
from tower.core.domain.errors import DomainError

WEB_PREFIX = "t12s_"  # web session (cookie)
SECURE_PREFIX = "t12k_"  # secure session (second cookie)
ACCESS_PREFIX = "t12u_"  # OAuth access token
REFRESH_PREFIX = "t12r_"  # OAuth refresh token
HANDLE_PREFIX = "t12h_"  # challenge handle, link or authorization code


def new_token(prefix: str) -> str:
    return prefix + secrets.token_urlsafe(32)


def digest(token: str) -> bytes:
    """SHA-256 of a 256-bit random token: no slow hash needed."""
    return hashlib.sha256(token.encode()).digest()


def _key(raw: str | None) -> bytes:
    if not raw:
        raise DomainError("TOWER_AUTH_ENCRYPTION_KEY is not set", code=ec.AUTH_NOT_CONFIGURED)
    key = base64.b64decode(raw)
    if len(key) != 32:
        raise DomainError(
            "TOWER_AUTH_ENCRYPTION_KEY must be 32 bytes (base64)", code=ec.AUTH_NOT_CONFIGURED
        )
    return key


def encrypt(raw_key: str | None, plaintext: bytes, *, context: bytes) -> bytes:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    nonce = secrets.token_bytes(12)
    return nonce + AESGCM(_key(raw_key)).encrypt(nonce, plaintext, context)


def decrypt(raw_key: str | None, blob: bytes, *, context: bytes) -> bytes:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    return AESGCM(_key(raw_key)).decrypt(blob[:12], blob[12:], context)


def ip_subject(raw_key: str | None, ip: str | None, day: str) -> str:
    """Quota subject for an IP address: keyed hash, rotating daily (no raw IP stored)."""
    key = raw_key.encode() if raw_key else b"tower-ip"
    mac = hmac.new(key, f"{day}|{ip or '-'}".encode(), hashlib.sha256).hexdigest()
    return f"ip:{mac[:32]}"
