"""Authentication rules (pure, stdlib only): session lifetimes, TOTP, PKCE, URL checks,
e-mail normalisation. See docs/auth.md."""

from __future__ import annotations

import base64
import hashlib
import hmac
import ipaddress
import struct
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from urllib.parse import urlsplit

# --- Sessions -----------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class SecurePolicy:
    """Secure session limits (seconds). A browser restores session cookies when a window
    is reopened, so the open window must send a presence signal: without one for
    ``presence`` seconds, the session is dead."""

    presence: int = 120
    idle: int = 900
    max_age: int = 3600


class SessionEnd(StrEnum):
    REVOKED = "revoked"
    EXPIRED = "expired"
    NO_PRESENCE = "no_presence"
    IDLE = "idle"
    MAX_AGE = "max_age"


def secure_session_end(
    now: datetime,
    *,
    created_at: datetime,
    last_seen_at: datetime,
    last_presence_at: datetime | None,
    revoked_at: datetime | None,
    policy: SecurePolicy,
) -> SessionEnd | None:
    """Why a secure session is no longer valid, or None if it still is."""
    if revoked_at is not None:
        return SessionEnd.REVOKED
    if now - created_at > timedelta(seconds=policy.max_age):
        return SessionEnd.MAX_AGE
    if now - (last_presence_at or created_at) > timedelta(seconds=policy.presence):
        return SessionEnd.NO_PRESENCE
    if now - last_seen_at > timedelta(seconds=policy.idle):
        return SessionEnd.IDLE
    return None


# --- TOTP (RFC 6238, SHA-1, 6 digits, 30 s) ------------------------------------------

TOTP_STEP = 30
TOTP_DIGITS = 6


def totp_code(secret: bytes, step: int) -> str:
    digest = hmac.new(secret, struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(value % 10**TOTP_DIGITS).zfill(TOTP_DIGITS)


def totp_match(secret: bytes, code: str, now: float, *, last_step: int, window: int = 1) -> int:
    """The time step the code matches (±``window`` steps), or 0. A step at or before
    ``last_step`` is refused: a code is never accepted twice."""
    code = code.strip().replace(" ", "")
    if len(code) != TOTP_DIGITS or not code.isdigit():
        return 0
    current = int(now // TOTP_STEP)
    for step in range(current - window, current + window + 1):
        if step > last_step and hmac.compare_digest(totp_code(secret, step), code):
            return step
    return 0


def totp_uri(secret: bytes, *, account_label: str, issuer: str) -> str:
    from urllib.parse import quote

    b32 = base64.b32encode(secret).decode().rstrip("=")
    label = quote(f"{issuer}:{account_label}")
    return f"otpauth://totp/{label}?secret={b32}&issuer={quote(issuer)}&digits=6&period=30"


# --- PKCE (RFC 7636) -----------------------------------------------------------------


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def pkce_challenge(verifier: str) -> str:
    return b64url(hashlib.sha256(verifier.encode()).digest())


def pkce_valid(verifier: str, challenge: str) -> bool:
    if not 43 <= len(verifier) <= 128:
        return False
    return hmac.compare_digest(pkce_challenge(verifier), challenge)


# --- URL checks ------------------------------------------------------------------------


def _is_loopback(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host.strip("[]")).is_loopback
    except ValueError:
        return False


def valid_redirect_uri(uri: str) -> bool:
    """OAuth client redirect URI: HTTPS, or http on a loopback address (native apps), or
    a private-use scheme with a dot (``com.example.app:/cb``); never a fragment."""
    if len(uri) > 2000 or "#" in uri:
        return False
    parts = urlsplit(uri)
    if parts.scheme == "https":
        return bool(parts.hostname)
    if parts.scheme == "http":
        return parts.hostname is not None and _is_loopback(parts.hostname)
    return "." in parts.scheme and parts.scheme not in {"javascript", "data", "file"}


def redirect_uri_matches(registered: str, requested: str) -> bool:
    """Exact match, except the port of a loopback http URI (RFC 8252 §7.3)."""
    if registered == requested:
        return True
    a, b = urlsplit(registered), urlsplit(requested)
    return (
        a.scheme == b.scheme == "http"
        and a.hostname is not None
        and _is_loopback(a.hostname)
        and a.hostname == b.hostname
        and a.path == b.path
        and a.query == b.query
    )


def valid_client_id_url(client_id: str) -> bool:
    """Client ID Metadata Document URL: HTTPS with a path, no fragment, no credentials,
    no dot segments."""
    if len(client_id) > 500:
        return False
    parts = urlsplit(client_id)
    return (
        parts.scheme == "https"
        and bool(parts.hostname)
        and parts.path not in ("", "/")
        and not parts.fragment
        and parts.username is None
        and parts.password is None
        and "/./" not in parts.path
        and "/../" not in parts.path
    )


def safe_return_to(url: str | None, allowed_origins: frozenset[str], default: str) -> str:
    """Where to send the browser after sign-in: only a URL on a trusted web origin
    (no open redirect)."""
    if not url:
        return default
    parts = urlsplit(url)
    origin = f"{parts.scheme}://{parts.netloc}".lower()
    if parts.scheme in ("http", "https") and origin in allowed_origins and "\\" not in url:
        return url
    return default


def origin_of(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}".lower()


# --- E-mail --------------------------------------------------------------------------

DISPOSABLE_DOMAINS = frozenset(
    {
        "10minutemail.com",
        "20minutemail.com",
        "dispostable.com",
        "emailondeck.com",
        "fakeinbox.com",
        "getnada.com",
        "guerrillamail.com",
        "guerrillamail.net",
        "jetable.org",
        "maildrop.cc",
        "mailinator.com",
        "mailnesia.com",
        "mintemail.com",
        "mohmal.com",
        "mytemp.email",
        "sharklasers.com",
        "spamgourmet.com",
        "temp-mail.org",
        "tempmail.com",
        "tempmail.net",
        "tempmailo.com",
        "throwawaymail.com",
        "trashmail.com",
        "yopmail.com",
        "yopmail.fr",
    }
)
"""Common throwaway domains (bounded list; a determined person can still get through:
the progressive quotas are the real defence)."""


def normalize_email(raw: str) -> str | None:
    """Lower-cased address, or None if it does not look like one."""
    value = raw.strip().lower()
    if len(value) > 254 or value.count("@") != 1:
        return None
    local, domain = value.split("@")
    if not local or "." not in domain or domain.startswith(".") or domain.endswith("."):
        return None
    if any(c.isspace() for c in value):
        return None
    return value


def is_disposable(email: str) -> bool:
    domain = email.rsplit("@", 1)[-1]
    return domain in DISPOSABLE_DOMAINS or any(domain.endswith("." + d) for d in DISPOSABLE_DOMAINS)


# --- Remote execution ----------------------------------------------------------------


def ops_challenge(
    *,
    command_id: int,
    stage: str,
    kind: str,
    mode: str,
    body: str,
    nonce: bytes,
    expires_at: int,
    preview_digest: str = "",
) -> bytes:
    """WebAuthn challenge of a remote command: binds the signature to the exact command,
    its stage, a nonce and an expiry (Unix seconds). Recomputed by the executor."""
    body_digest = hashlib.sha256(body.encode()).hexdigest()
    canonical = "\n".join(
        (
            "tower-ops-v1",
            str(command_id),
            stage,
            kind,
            mode,
            body_digest,
            nonce.hex(),
            str(expires_at),
            preview_digest,
        )
    )
    return hashlib.sha256(canonical.encode()).digest()


def confirm_challenge(nonce: bytes, action: str, target: str) -> bytes:
    """WebAuthn challenge of a per-action reconfirmation (``users:ban``…)."""
    return hashlib.sha256(f"tower-confirm-v1\n{action}\n{target}\n{nonce.hex()}".encode()).digest()
