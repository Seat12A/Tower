"""Sign-in, sessions, second factors, OAuth clients, remote execution and quotas
(redesign session 3). See docs/auth.md and docs/ops.md."""

from __future__ import annotations

from datetime import date, datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    ForeignKey,
    Identity,
    Index,
    Integer,
    LargeBinary,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from tower.core.db.base import Base
from tower.core.models._helpers import check_in


class IdentityProvider(StrEnum):
    """Sign-in providers whose subject is not an X or Discord ID (those use
    ``account_links``, BIGINT)."""

    GOOGLE = "google"
    APPLE = "apple"
    GITHUB = "github"
    EMAIL = "email"


class SessionKind(StrEnum):
    WEB = "web"  # normal sign-in (cookie)
    SECURE = "secure"  # second token, opened with a second factor (critical permissions)
    OAUTH = "oauth"  # access token issued to an OAuth client (MCP, other apps)


class SecondFactor(StrEnum):
    WEBAUTHN = "webauthn"
    TOTP = "totp"
    RECOVERY = "recovery"


class ChallengePurpose(StrEnum):
    OAUTH_LOGIN = "oauth_login"  # sign-in through an external provider (state, PKCE)
    EMAIL_LOGIN = "email_login"  # sign-in link sent by e-mail
    WEBAUTHN_REGISTER = "webauthn_register"
    WEBAUTHN_LOGIN = "webauthn_login"  # passkey sign-in
    SECURE_OPEN = "secure_open"  # opening a secure session
    CONFIRM = "confirm"  # per-action reconfirmation (users:ban, account deletion)
    AUTHORIZE = "authorize"  # pending OAuth authorization request (consent)
    AUTH_CODE = "auth_code"  # OAuth authorization code


class OpsKind(StrEnum):
    SQL = "sql"
    PYTHON = "python"


class OpsMode(StrEnum):
    READ = "read"
    WRITE = "write"


class OpsStatus(StrEnum):
    AWAITING_SIGNATURE = "awaiting_signature"
    QUEUED = "queued"
    RUNNING = "running"
    PREVIEWED = "previewed"  # write: executed then rolled back, awaiting a commit signature
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    REJECTED = "rejected"  # signature, permission or freshness check failed
    EXPIRED = "expired"


class OpsStage(StrEnum):
    RUN = "run"  # read query or Python code
    PREVIEW = "preview"  # write query, executed in a rolled-back transaction
    COMMIT = "commit"  # write query, committed (second signature)


class AccountIdentity(Base):
    """External sign-in identity stored by its subject at the provider, never by name."""

    __tablename__ = "account_identities"
    __table_args__ = (
        check_in("provider", IdentityProvider, "provider"),
        UniqueConstraint("provider", "subject", name="uq_account_identities_subject"),
        Index("ix_account_identities_account", "account_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"))
    provider: Mapped[str] = mapped_column(Text)
    subject: Mapped[str] = mapped_column(Text)
    """Stable ID at the provider (``sub``); the normalised address for ``email``."""
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    last_used_at: Mapped[datetime | None]


class WebAuthnCredential(Base):
    """Security key or passkey. ``ops_mac`` is set only by the ops executor's own secret:
    a credential without a valid MAC can never sign a remote command."""

    __tablename__ = "webauthn_credentials"
    __table_args__ = (Index("ix_webauthn_credentials_account", "account_id"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"))
    credential_id: Mapped[bytes] = mapped_column(LargeBinary, unique=True)
    public_key: Mapped[bytes] = mapped_column(LargeBinary)
    sign_count: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    transports: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=text("'{}'"))
    name: Mapped[str | None] = mapped_column(Text)
    discoverable: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    """Passkey usable to sign in without a username."""
    ops_mac: Mapped[bytes | None] = mapped_column(LargeBinary(32))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    last_used_at: Mapped[datetime | None]


class TotpFactor(Base):
    __tablename__ = "totp_factors"

    account_id: Mapped[int] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True
    )
    secret_enc: Mapped[bytes] = mapped_column(LargeBinary)
    """AES-GCM encrypted with ``TOWER_AUTH_ENCRYPTION_KEY`` (nonce prepended)."""
    confirmed_at: Mapped[datetime | None]
    last_step: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    """Last accepted time step: a code is never accepted twice."""
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class RecoveryCode(Base):
    __tablename__ = "recovery_codes"
    __table_args__ = (Index("ix_recovery_codes_account", "account_id"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"))
    code_hash: Mapped[bytes] = mapped_column(LargeBinary(32), unique=True)
    used_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class AuthSession(Base):
    """Server-side session: normal web session, secure session (child of a web session)
    or OAuth access token. Only token hashes are stored."""

    __tablename__ = "auth_sessions"
    __table_args__ = (
        check_in("kind", SessionKind, "kind"),
        check_in("factor", SecondFactor, "factor"),
        Index("ix_auth_sessions_account", "account_id"),
        Index("ix_auth_sessions_parent", "parent_id"),
        Index("ix_auth_sessions_expires", "expires_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(Text)
    token_hash: Mapped[bytes] = mapped_column(LargeBinary(32), unique=True)
    refresh_hash: Mapped[bytes | None] = mapped_column(LargeBinary(32), unique=True)
    parent_id: Mapped[int | None] = mapped_column(
        ForeignKey("auth_sessions.id", ondelete="CASCADE")
    )
    client_id: Mapped[str | None] = mapped_column(Text)
    audience: Mapped[str | None] = mapped_column(Text)
    scope: Mapped[str | None] = mapped_column(Text)
    method: Mapped[str | None] = mapped_column(Text)
    """Sign-in method of a web session (``discord``, ``passkey``…)."""
    factor: Mapped[str | None] = mapped_column(Text)
    user_agent: Mapped[str | None] = mapped_column(Text)
    ip: Mapped[str | None] = mapped_column(Text)
    """Kept for secure sessions only (security alerts)."""
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    last_seen_at: Mapped[datetime] = mapped_column(server_default=func.now())
    last_presence_at: Mapped[datetime | None]
    expires_at: Mapped[datetime]
    refresh_expires_at: Mapped[datetime | None]
    revoked_at: Mapped[datetime | None]


class AuthChallenge(Base):
    """Single-use, short-lived challenge or pending request (OAuth state, WebAuthn
    challenge, e-mail link, authorization code). Looked up by the hash of its handle."""

    __tablename__ = "auth_challenges"
    __table_args__ = (
        check_in("purpose", ChallengePurpose, "purpose"),
        Index("ix_auth_challenges_expires", "expires_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    handle_hash: Mapped[bytes] = mapped_column(LargeBinary(32), unique=True)
    purpose: Mapped[str] = mapped_column(Text)
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"))
    session_id: Mapped[int | None] = mapped_column(
        ForeignKey("auth_sessions.id", ondelete="CASCADE")
    )
    challenge: Mapped[bytes | None] = mapped_column(LargeBinary)
    data: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    expires_at: Mapped[datetime]
    used_at: Mapped[datetime | None]


class OAuthClient(Base):
    """Client registered dynamically (RFC 7591): public, PKCE only, no secret."""

    __tablename__ = "oauth_clients"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    client_id: Mapped[str] = mapped_column(Text, unique=True)
    name: Mapped[str] = mapped_column(Text)
    redirect_uris: Mapped[list[str]] = mapped_column(ARRAY(Text))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    last_used_at: Mapped[datetime | None]


class OpsCommand(Base):
    """Remote command (``ops:execute``), signed by security keys and verified by the
    ops executor itself. See docs/ops.md."""

    __tablename__ = "ops_commands"
    __table_args__ = (
        check_in("kind", OpsKind, "kind"),
        check_in("mode", OpsMode, "mode"),
        check_in("status", OpsStatus, "status"),
        check_in("stage", OpsStage, "stage"),
        Index("ix_ops_commands_created", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="RESTRICT"))
    kind: Mapped[str] = mapped_column(Text)
    mode: Mapped[str] = mapped_column(Text)
    body: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default=text("'awaiting_signature'"))
    stage: Mapped[str] = mapped_column(Text)
    nonce: Mapped[bytes] = mapped_column(LargeBinary(16))
    expires_at: Mapped[datetime]
    signatures: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default=text("'[]'"))
    preview: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())


class QuotaCounter(Base):
    """Daily usage counter. ``subject`` is ``account:<id>`` or ``ip:<keyed hash>``
    (no raw IP address is stored)."""

    __tablename__ = "quota_counters"
    __table_args__ = (Index("ix_quota_counters_day", "day"),)

    subject: Mapped[str] = mapped_column(Text, primary_key=True)
    quota: Mapped[str] = mapped_column(Text, primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    used: Mapped[int] = mapped_column(Integer, server_default=text("0"))
