"""Second factors (security keys, passkeys, TOTP, recovery codes), secure sessions and
per-action reconfirmation (docs/auth.md, "Session sécurisée").

A secure session is a second token, child of a web session, opened with a second
factor even right after signing in. Critical permissions are usable only with it."""

from __future__ import annotations

import base64
import contextlib
import secrets
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from tower.core.auth import passkeys
from tower.core.auth.secrets import SECURE_PREFIX, decrypt, digest, encrypt, new_token
from tower.core.domain import error_codes as ec
from tower.core.domain.auth import (
    SecurePolicy,
    confirm_challenge,
    secure_session_end,
    totp_match,
    totp_uri,
)
from tower.core.domain.errors import (
    Conflict,
    InvalidInput,
    NotFound,
    PermissionDenied,
    QuotaExceeded,
    Unauthenticated,
)
from tower.core.domain.quotas import Quota
from tower.core.domain.security import Actor
from tower.core.events.outbox import publish
from tower.core.models.login import (
    AuthSession,
    ChallengePurpose,
    RecoveryCode,
    SecondFactor,
    SessionKind,
    TotpFactor,
    WebAuthnCredential,
)
from tower.core.usecases import quotas
from tower.core.usecases.signin import (
    ClientInfo,
    _web_session_id,
    create_challenge,
    require_recent_login,
    take_challenge,
)

RECOVERY_CODES = 10
CONFIRMATION_TTL = timedelta(minutes=2)
_TOTP_CONTEXT = b"tower-totp-v1"


@dataclass(frozen=True, slots=True)
class FactorSettings:
    rp: passkeys.RelyingParty
    encryption_key: str | None
    recent_seconds: int
    failures_per_day: int
    policy: SecurePolicy


@dataclass(frozen=True, slots=True)
class FactorStatus:
    credentials: list[WebAuthnCredential]
    totp: bool
    recovery_left: int


def _account_id(actor: Actor) -> int:
    _web_session_id(actor)  # second factors are managed on the website only
    return int(actor.id or 0)


async def status(session: AsyncSession, actor: Actor) -> FactorStatus:
    account_id = _account_id(actor)
    creds = list(
        await session.scalars(
            select(WebAuthnCredential)
            .where(WebAuthnCredential.account_id == account_id)
            .order_by(WebAuthnCredential.id)
        )
    )
    totp = await session.scalar(
        select(TotpFactor.account_id).where(
            TotpFactor.account_id == account_id, TotpFactor.confirmed_at.is_not(None)
        )
    )
    left = await session.scalar(
        select(func.count()).where(
            RecoveryCode.account_id == account_id, RecoveryCode.used_at.is_(None)
        )
    )
    return FactorStatus(creds, totp is not None, int(left or 0))


async def _has_factor(session: AsyncSession, account_id: int) -> bool:
    cred = await session.scalar(
        select(WebAuthnCredential.id).where(WebAuthnCredential.account_id == account_id).limit(1)
    )
    if cred is not None:
        return True
    totp = await session.scalar(
        select(TotpFactor.account_id).where(
            TotpFactor.account_id == account_id, TotpFactor.confirmed_at.is_not(None)
        )
    )
    return totp is not None


async def _require_factor_change(session: AsyncSession, actor: Actor, cfg: FactorSettings) -> int:
    """Adding a factor needs a secure session once one exists (otherwise a stolen normal
    session could add the attacker's key); the very first one needs a recent sign-in."""
    account_id = _account_id(actor)
    if await _has_factor(session, account_id):
        if not actor.secure:
            raise PermissionDenied(
                "Changing second factors needs a secure session",
                code=ec.AUTH_SECURE_SESSION_REQUIRED,
            )
    else:
        await require_recent_login(session, actor, cfg.recent_seconds)
    return account_id


def _require_secure(actor: Actor) -> int:
    account_id = _account_id(actor)
    if not actor.secure:
        raise PermissionDenied(
            "This action needs a secure session", code=ec.AUTH_SECURE_SESSION_REQUIRED
        )
    return account_id


async def _factor_event(
    session: AsyncSession, actor: Actor, topic: str, factor: str, **extra: str
) -> None:
    account_id = actor.account_id
    await publish(
        session,
        topic,
        {"account_id": str(account_id), "factor": factor, **extra},
        aggregate_type="account",
        aggregate_id=account_id,
        actor=actor.label,
    )


# --- Security keys and passkeys ------------------------------------------------------------


async def webauthn_register_options(
    session: AsyncSession, actor: Actor, cfg: FactorSettings, *, passkey: bool
) -> tuple[str, dict[str, Any]]:
    account_id = await _require_factor_change(session, actor, cfg)
    existing = list(
        await session.scalars(
            select(WebAuthnCredential.credential_id).where(
                WebAuthnCredential.account_id == account_id
            )
        )
    )
    challenge = secrets.token_bytes(32)
    options = passkeys.registration_options(
        cfg.rp,
        challenge=challenge,
        user_id=f"tower-account-{account_id}".encode(),
        user_name=f"account-{account_id}",
        exclude=existing,
        passkey=passkey,
    )
    handle = await create_challenge(
        session,
        ChallengePurpose.WEBAUTHN_REGISTER,
        ttl=timedelta(minutes=5),
        account_id=account_id,
        session_id=actor.session_id,
        challenge=challenge,
        data={"passkey": passkey},
    )
    return handle, options


async def webauthn_register(
    session: AsyncSession,
    actor: Actor,
    cfg: FactorSettings,
    handle: str,
    credential: dict[str, Any],
    name: str | None,
) -> WebAuthnCredential:
    account_id = await _require_factor_change(session, actor, cfg)
    row = await take_challenge(session, handle, ChallengePurpose.WEBAUTHN_REGISTER)
    if row.account_id != account_id or row.challenge is None:
        raise InvalidInput("Challenge belongs to another account", code=ec.AUTH_CHALLENGE_INVALID)
    passkey = bool(row.data.get("passkey"))
    new = passkeys.verify_registration(cfg.rp, credential, challenge=row.challenge, passkey=passkey)
    taken = await session.scalar(
        select(WebAuthnCredential.id).where(WebAuthnCredential.credential_id == new.credential_id)
    )
    if taken is not None:
        raise Conflict("This key is already registered", code=ec.AUTH_IDENTITY_TAKEN)
    cred = WebAuthnCredential(
        account_id=account_id,
        credential_id=new.credential_id,
        public_key=new.public_key,
        sign_count=new.sign_count,
        name=(name or ("Passkey" if passkey else "Security key"))[:60],
        discoverable=new.discoverable,
    )
    session.add(cred)
    await session.flush()
    await _factor_event(session, actor, "auth.factor_added", "webauthn", credential=str(cred.id))
    return cred


async def remove_credential(session: AsyncSession, actor: Actor, credential_id: int) -> None:
    account_id = _require_secure(actor)
    cred = await session.get(WebAuthnCredential, credential_id)
    if cred is None or cred.account_id != account_id:
        raise NotFound("Security key not found", code=ec.GEN_NOT_FOUND)
    if cred.discoverable:
        from tower.core.usecases.signin import list_methods

        if len(await list_methods(session, account_id)) <= 1:
            raise Conflict("The last sign-in method cannot be removed", code=ec.AUTH_LAST_METHOD)
    await session.delete(cred)
    await session.flush()
    await _factor_event(
        session, actor, "auth.factor_removed", "webauthn", credential=str(credential_id)
    )


# --- TOTP and recovery codes ---------------------------------------------------------------


async def totp_enroll(session: AsyncSession, actor: Actor, cfg: FactorSettings) -> tuple[str, str]:
    """Start an authenticator-app enrolment: returns (otpauth URI, base32 secret). The
    factor is inactive until a first code confirms it."""
    account_id = await _require_factor_change(session, actor, cfg)
    current = await session.get(TotpFactor, account_id)
    if current is not None and current.confirmed_at is not None:
        raise Conflict("An authenticator app is already registered", code=ec.GEN_CONFLICT)
    secret = secrets.token_bytes(20)
    blob = encrypt(cfg.encryption_key, secret, context=_TOTP_CONTEXT)
    if current is None:
        session.add(TotpFactor(account_id=account_id, secret_enc=blob))
    else:
        current.secret_enc = blob
        current.last_step = 0
    await session.flush()
    b32 = base64.b32encode(secret).decode().rstrip("=")
    return totp_uri(secret, account_label=f"account-{account_id}", issuer=cfg.rp.name), b32


async def totp_confirm(
    session: AsyncSession, actor: Actor, cfg: FactorSettings, code: str
) -> list[str]:
    """Activate the app with a first code; returns fresh recovery codes (shown once)."""
    account_id = await _require_factor_change(session, actor, cfg)
    factor = await session.get(TotpFactor, account_id, with_for_update=True)
    if factor is None or factor.confirmed_at is not None:
        raise InvalidInput("No enrolment in progress", code=ec.AUTH_CHALLENGE_INVALID)
    await _check_failures(session, account_id, cfg)
    secret = decrypt(cfg.encryption_key, factor.secret_enc, context=_TOTP_CONTEXT)
    step = totp_match(secret, code, time.time(), last_step=factor.last_step)
    if not step:
        await _record_failure(session, account_id, cfg)
        raise Unauthenticated("Wrong code", code=ec.AUTH_FACTOR_REJECTED)
    factor.last_step = step
    factor.confirmed_at = datetime.now(UTC)
    await _factor_event(session, actor, "auth.factor_added", "totp")
    return await _new_recovery_codes(session, account_id)


async def totp_remove(session: AsyncSession, actor: Actor) -> None:
    account_id = _require_secure(actor)
    factor = await session.get(TotpFactor, account_id)
    if factor is None:
        raise NotFound("No authenticator app", code=ec.GEN_NOT_FOUND)
    await session.delete(factor)
    await session.flush()
    await _factor_event(session, actor, "auth.factor_removed", "totp")


async def regenerate_recovery_codes(session: AsyncSession, actor: Actor) -> list[str]:
    account_id = _require_secure(actor)
    codes = await _new_recovery_codes(session, account_id)
    await _factor_event(session, actor, "auth.recovery_codes_regenerated", "recovery")
    return codes


async def _new_recovery_codes(session: AsyncSession, account_id: int) -> list[str]:
    await session.execute(
        update(RecoveryCode)
        .where(RecoveryCode.account_id == account_id, RecoveryCode.used_at.is_(None))
        .values(used_at=func.now())
    )
    codes = ["-".join(secrets.token_hex(3) for _ in range(3)) for _ in range(RECOVERY_CODES)]
    session.add_all(RecoveryCode(account_id=account_id, code_hash=digest(c)) for c in codes)
    await session.flush()
    return codes


# --- Attempt limits ------------------------------------------------------------------------


def _failure_subject(account_id: int) -> str:
    return f"account:{account_id}"


async def _check_failures(session: AsyncSession, account_id: int, cfg: FactorSettings) -> None:
    from tower.core.models.login import QuotaCounter

    used = await session.scalar(
        select(QuotaCounter.used).where(
            QuotaCounter.subject == _failure_subject(account_id),
            QuotaCounter.quota == Quota.FACTOR_FAILURES.value,
            QuotaCounter.day == datetime.now(UTC).date(),
        )
    )
    if (used or 0) >= cfg.failures_per_day:
        raise QuotaExceeded("Too many failed attempts today", code=ec.AUTH_TOO_MANY_ATTEMPTS)


async def _record_failure(session: AsyncSession, account_id: int, cfg: FactorSettings) -> None:
    """Count a failed attempt in its own transaction: the request's transaction is
    rolled back by the error that follows."""
    from sqlalchemy.ext.asyncio import AsyncEngine

    bind = session.bind
    if not isinstance(bind, AsyncEngine):  # pragma: no cover (sessions are engine-bound)
        return
    async with AsyncSession(bind, expire_on_commit=False) as own, own.begin():
        with contextlib.suppress(QuotaExceeded):
            await quotas.consume_subject(
                own,
                _failure_subject(account_id),
                Quota.FACTOR_FAILURES,
                cfg.failures_per_day + 1_000,
            )
        await publish(
            own,
            "auth.factor_failed",
            {"account_id": str(account_id)},
            aggregate_type="account",
            aggregate_id=account_id,
            actor=f"account:{account_id}",
        )


# --- Secure sessions ------------------------------------------------------------------------


async def secure_options(
    session: AsyncSession, actor: Actor, cfg: FactorSettings
) -> tuple[str | None, dict[str, Any] | None, bool]:
    """Options to open a secure session: (handle, WebAuthn options or None, TOTP
    available)."""
    account_id = _account_id(actor)
    creds = list(
        await session.scalars(
            select(WebAuthnCredential.credential_id).where(
                WebAuthnCredential.account_id == account_id
            )
        )
    )
    st = await status(session, actor)
    if not creds and not st.totp:
        raise Conflict("No second factor registered", code=ec.AUTH_FACTOR_MISSING)
    if not creds:
        return None, None, st.totp
    challenge = secrets.token_bytes(32)
    options = passkeys.authentication_options(
        cfg.rp, challenge=challenge, allow=creds, user_verification=False
    )
    handle = await create_challenge(
        session,
        ChallengePurpose.SECURE_OPEN,
        ttl=timedelta(minutes=5),
        account_id=account_id,
        session_id=actor.session_id,
        challenge=challenge,
    )
    return handle, options, st.totp


async def _verify_key(
    session: AsyncSession,
    cfg: FactorSettings,
    account_id: int,
    credential: dict[str, Any],
    challenge: bytes,
) -> WebAuthnCredential:
    cred = await session.scalar(
        select(WebAuthnCredential)
        .where(
            WebAuthnCredential.credential_id == passkeys.credential_id_of(credential),
            WebAuthnCredential.account_id == account_id,
        )
        .with_for_update()
    )
    if cred is None:
        raise Unauthenticated("Unknown security key", code=ec.AUTH_FACTOR_REJECTED)
    cred.sign_count = passkeys.verify_assertion(
        cfg.rp,
        credential,
        challenge=challenge,
        public_key=cred.public_key,
        sign_count=cred.sign_count,
        user_verification=False,
    )
    cred.last_used_at = datetime.now(UTC)
    return cred


async def open_secure(
    session: AsyncSession,
    actor: Actor,
    cfg: FactorSettings,
    client: ClientInfo,
    *,
    handle: str | None = None,
    credential: dict[str, Any] | None = None,
    totp_code: str | None = None,
    recovery_code: str | None = None,
) -> tuple[str, AuthSession]:
    """Open a secure session with exactly one factor; returns (token, session)."""
    parent_id = _web_session_id(actor)
    account_id = _account_id(actor)
    await _check_failures(session, account_id, cfg)
    factor: SecondFactor
    try:
        if credential is not None:
            row = await take_challenge(session, handle, ChallengePurpose.SECURE_OPEN)
            if row.account_id != account_id or row.session_id != parent_id or not row.challenge:
                raise InvalidInput("Challenge mismatch", code=ec.AUTH_CHALLENGE_INVALID)
            await _verify_key(session, cfg, account_id, credential, row.challenge)
            factor = SecondFactor.WEBAUTHN
        elif totp_code is not None:
            totp = await session.get(TotpFactor, account_id, with_for_update=True)
            if totp is None or totp.confirmed_at is None:
                raise Conflict("No authenticator app", code=ec.AUTH_FACTOR_MISSING)
            secret = decrypt(cfg.encryption_key, totp.secret_enc, context=_TOTP_CONTEXT)
            step = totp_match(secret, totp_code, time.time(), last_step=totp.last_step)
            if not step:
                raise Unauthenticated("Wrong code", code=ec.AUTH_FACTOR_REJECTED)
            totp.last_step = step
            factor = SecondFactor.TOTP
        elif recovery_code is not None:
            used = await session.scalar(
                update(RecoveryCode)
                .where(
                    RecoveryCode.account_id == account_id,
                    RecoveryCode.code_hash == digest(recovery_code.strip().lower()),
                    RecoveryCode.used_at.is_(None),
                )
                .values(used_at=func.now())
                .returning(RecoveryCode.id)
            )
            if used is None:
                raise Unauthenticated("Wrong recovery code", code=ec.AUTH_FACTOR_REJECTED)
            factor = SecondFactor.RECOVERY
        else:
            raise InvalidInput("No second factor given", code=ec.GEN_INVALID_INPUT)
    except Unauthenticated:
        await _record_failure(session, account_id, cfg)
        raise
    moment = datetime.now(UTC)
    # One secure session per web session: opening again replaces the previous one.
    await session.execute(
        update(AuthSession)
        .where(
            AuthSession.parent_id == parent_id,
            AuthSession.kind == SessionKind.SECURE.value,
            AuthSession.revoked_at.is_(None),
        )
        .values(revoked_at=moment)
    )
    token = new_token(SECURE_PREFIX)
    row_session = AuthSession(
        account_id=account_id,
        kind=SessionKind.SECURE.value,
        token_hash=digest(token),
        parent_id=parent_id,
        factor=factor.value,
        user_agent=client.short_agent,
        ip=client.ip,
        created_at=moment,
        last_seen_at=moment,
        last_presence_at=moment,
        expires_at=moment + timedelta(seconds=cfg.policy.max_age),
    )
    session.add(row_session)
    await session.flush()
    await publish(
        session,
        "auth.secure_session_opened",
        {
            "account_id": str(account_id),
            "session_id": str(row_session.id),
            "factor": factor.value,
            "user_agent": client.short_agent,
            "ip": client.ip,
        },
        aggregate_type="account",
        aggregate_id=account_id,
        actor=actor.label,
    )
    return token, row_session


async def load_secure(
    session: AsyncSession,
    token: str,
    parent_id: int,
    policy: SecurePolicy,
    *,
    now: datetime | None = None,
) -> AuthSession | None:
    """The live secure session of this web session; a dead one is revoked on sight."""
    moment = now or datetime.now(UTC)
    row = await session.scalar(
        select(AuthSession).where(
            AuthSession.token_hash == digest(token),
            AuthSession.kind == SessionKind.SECURE.value,
            AuthSession.parent_id == parent_id,
        )
    )
    if row is None:
        return None
    end = secure_session_end(
        moment,
        created_at=row.created_at,
        last_seen_at=row.last_seen_at,
        last_presence_at=row.last_presence_at,
        revoked_at=row.revoked_at,
        policy=policy,
    )
    if end is not None:
        if row.revoked_at is None:
            await session.execute(
                update(AuthSession).where(AuthSession.id == row.id).values(revoked_at=moment)
            )
        return None
    if moment - row.last_seen_at > timedelta(seconds=10):
        await session.execute(
            update(AuthSession).where(AuthSession.id == row.id).values(last_seen_at=moment)
        )
    return row


async def presence(
    session: AsyncSession, actor: Actor, policy: SecurePolicy, *, now: datetime | None = None
) -> datetime:
    """Presence signal of the open window (does not count as activity)."""
    if not actor.secure or actor.session_id is None:
        raise Unauthenticated("No secure session", code=ec.AUTH_SESSION_INVALID)
    moment = now or datetime.now(UTC)
    await session.execute(
        update(AuthSession)
        .where(
            AuthSession.parent_id == actor.session_id,
            AuthSession.kind == SessionKind.SECURE.value,
            AuthSession.revoked_at.is_(None),
        )
        .values(last_presence_at=moment)
    )
    return moment + timedelta(seconds=policy.presence)


async def close_secure(session: AsyncSession, actor: Actor) -> None:
    parent_id = _web_session_id(actor)
    await session.execute(
        update(AuthSession)
        .where(
            AuthSession.parent_id == parent_id,
            AuthSession.kind == SessionKind.SECURE.value,
            AuthSession.revoked_at.is_(None),
        )
        .values(revoked_at=func.now())
    )
    await publish(
        session,
        "auth.secure_session_closed",
        {"account_id": str(actor.account_id)},
        aggregate_type="account",
        aggregate_id=actor.account_id,
        actor=actor.label,
    )


# --- Per-action reconfirmation -------------------------------------------------------------


async def confirmation_options(
    session: AsyncSession, actor: Actor, cfg: FactorSettings, action: str, target: str
) -> tuple[str, dict[str, Any]]:
    """A key challenge bound to one action on one target (``users:ban`` on an account,
    account deletion). Security keys only: TOTP is not accepted here."""
    account_id = _require_secure(actor)
    creds = list(
        await session.scalars(
            select(WebAuthnCredential.credential_id).where(
                WebAuthnCredential.account_id == account_id
            )
        )
    )
    if not creds:
        raise Conflict("A security key is required", code=ec.AUTH_FACTOR_MISSING)
    nonce = secrets.token_bytes(16)
    challenge = confirm_challenge(nonce, action, target)
    options = passkeys.authentication_options(
        cfg.rp, challenge=challenge, allow=creds, user_verification=False
    )
    handle = await create_challenge(
        session,
        ChallengePurpose.CONFIRM,
        ttl=CONFIRMATION_TTL,
        account_id=account_id,
        session_id=actor.session_id,
        challenge=challenge,
        data={"action": action, "target": target},
    )
    return handle, options


async def confirm_action(
    session: AsyncSession,
    actor: Actor,
    cfg: FactorSettings,
    handle: str,
    credential: dict[str, Any],
    action: str,
    target: str,
) -> None:
    """Consume a confirmation: the key signature must be fresh, single-use, from the same
    web session and bound to exactly this action and target."""
    account_id = _require_secure(actor)
    row = await take_challenge(session, handle, ChallengePurpose.CONFIRM)
    if (
        row.account_id != account_id
        or row.session_id != actor.session_id
        or row.data.get("action") != action
        or row.data.get("target") != target
        or row.challenge is None
    ):
        raise PermissionDenied(
            "Confirmation does not match this action", code=ec.AUTH_CONFIRMATION_REQUIRED
        )
    try:
        await _verify_key(session, cfg, account_id, credential, row.challenge)
    except Unauthenticated:
        await _record_failure(session, account_id, cfg)
        raise
