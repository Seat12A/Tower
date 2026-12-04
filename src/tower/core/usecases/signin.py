"""Sign-in, sign-up, linked methods and server-side sessions (docs/auth.md).

Every session token is random, stored only as a SHA-256 hash, and revocable. Writes
publish an event in the same transaction (hence an audit entry)."""

from __future__ import annotations

import secrets
from collections.abc import Collection
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from tower.core.auth import passkeys
from tower.core.auth.secrets import (
    HANDLE_PREFIX,
    WEB_PREFIX,
    digest,
    ip_subject,
    new_token,
)
from tower.core.domain import error_codes as ec
from tower.core.domain.auth import is_disposable, normalize_email
from tower.core.domain.errors import (
    Conflict,
    InvalidInput,
    NotFound,
    PermissionDenied,
    QuotaExceeded,
    Unauthenticated,
)
from tower.core.domain.quotas import Quota
from tower.core.domain.security import Actor, ActorKind
from tower.core.events.outbox import publish
from tower.core.models.auth import Account, AccountLink, AccountStatus, LinkProvider
from tower.core.models.login import (
    AccountIdentity,
    AuthChallenge,
    AuthSession,
    ChallengePurpose,
    IdentityProvider,
    SessionKind,
    WebAuthnCredential,
)
from tower.core.ports.identity import AuthorizationRequest, ExternalIdentity
from tower.core.usecases import quotas

LINK_PROVIDERS = frozenset(p.value for p in LinkProvider)  # x, discord: BIGINT ids
IDENTITY_PROVIDERS = frozenset(p.value for p in IdentityProvider)
CHALLENGE_TTL = timedelta(minutes=10)
EMAIL_LINK_TTL = timedelta(minutes=15)
_SEEN_THROTTLE = timedelta(seconds=60)


@dataclass(frozen=True, slots=True)
class ClientInfo:
    user_agent: str | None = None
    ip: str | None = None

    @property
    def short_agent(self) -> str | None:
        return self.user_agent[:200] if self.user_agent else None


@dataclass(frozen=True, slots=True)
class IssuedSession:
    token: str
    session_id: int
    account_id: int
    expires_at: datetime
    created: bool = False
    """A new account was created by this sign-in."""


@dataclass(frozen=True, slots=True)
class PendingLogin:
    provider: str
    request: AuthorizationRequest
    return_to: str
    intent: str
    account_id: int | None


def _now(now: datetime | None) -> datetime:
    return now or datetime.now(UTC)


# --- Challenges ---------------------------------------------------------------------


async def create_challenge(
    session: AsyncSession,
    purpose: ChallengePurpose,
    *,
    ttl: timedelta = CHALLENGE_TTL,
    account_id: int | None = None,
    session_id: int | None = None,
    challenge: bytes | None = None,
    data: dict[str, Any] | None = None,
    now: datetime | None = None,
) -> str:
    """A single-use handle; only its hash is stored."""
    handle = new_token(HANDLE_PREFIX)
    session.add(
        AuthChallenge(
            handle_hash=digest(handle),
            purpose=purpose.value,
            account_id=account_id,
            session_id=session_id,
            challenge=challenge,
            data=data or {},
            expires_at=_now(now) + ttl,
        )
    )
    await session.flush()
    return handle


async def take_challenge(
    session: AsyncSession,
    handle: str | None,
    purpose: ChallengePurpose,
    *,
    now: datetime | None = None,
) -> AuthChallenge:
    """Consume a challenge atomically: a second use, an expired or a foreign-purpose
    handle all fail the same way."""
    if not handle:
        raise InvalidInput("Missing challenge", code=ec.AUTH_CHALLENGE_INVALID)
    row: AuthChallenge | None = await session.scalar(
        update(AuthChallenge)
        .where(
            AuthChallenge.handle_hash == digest(handle),
            AuthChallenge.purpose == purpose.value,
            AuthChallenge.used_at.is_(None),
            AuthChallenge.expires_at > _now(now),
        )
        .values(used_at=_now(now))
        .returning(AuthChallenge)
    )
    if row is None:
        raise InvalidInput(
            "Challenge invalid, expired or already used", code=ec.AUTH_CHALLENGE_INVALID
        )
    return row


async def purge_challenges(session: AsyncSession, *, now: datetime | None = None) -> int:
    """Drop expired challenges and long-dead sessions (hangar maintenance)."""
    moment = _now(now)
    a = await session.execute(
        delete(AuthChallenge).where(AuthChallenge.expires_at < moment - timedelta(days=1))
    )
    b = await session.execute(
        delete(AuthSession).where(
            func.coalesce(AuthSession.refresh_expires_at, AuthSession.expires_at)
            < moment - timedelta(days=7)
        )
    )
    return int(a.rowcount or 0) + int(b.rowcount or 0)  # type: ignore[attr-defined]


# --- Accounts and identities ------------------------------------------------------------


async def find_account(session: AsyncSession, provider: str, subject: str) -> Account | None:
    if provider in LINK_PROVIDERS:
        try:
            external_id = int(subject)
        except ValueError:
            return None
        return await session.scalar(
            select(Account)
            .join(AccountLink, AccountLink.account_id == Account.id)
            .where(AccountLink.provider == provider, AccountLink.external_id == external_id)
        )
    return await session.scalar(
        select(Account)
        .join(AccountIdentity, AccountIdentity.account_id == Account.id)
        .where(AccountIdentity.provider == provider, AccountIdentity.subject == subject)
    )


async def _attach(session: AsyncSession, account_id: int, provider: str, subject: str) -> None:
    if provider in LINK_PROVIDERS:
        taken = await session.scalar(
            select(AccountLink.id).where(
                AccountLink.account_id == account_id, AccountLink.provider == provider
            )
        )
        if taken is not None:
            raise Conflict(
                "Another identity of this provider is already linked",
                code=ec.AUTH_IDENTITY_TAKEN,
                provider=provider,
            )
        session.add(AccountLink(account_id=account_id, provider=provider, external_id=int(subject)))
    elif provider in IDENTITY_PROVIDERS:
        session.add(AccountIdentity(account_id=account_id, provider=provider, subject=subject))
    else:
        raise InvalidInput("Unknown provider", code=ec.AUTH_PROVIDER_UNAVAILABLE)
    await session.flush()


async def sign_in_with_identity(
    session: AsyncSession,
    identity: ExternalIdentity,
    client: ClientInfo,
    *,
    session_days: int,
    signups_per_ip: int,
    ip_key: str | None,
    now: datetime | None = None,
) -> IssuedSession:
    """Sign in, creating the account on first use (limited per network and per day)."""
    moment = _now(now)
    await session.execute(
        select(
            func.pg_advisory_xact_lock(
                func.hashtext(f"identity:{identity.provider}:{identity.subject}")
            )
        )
    )
    account = await find_account(session, identity.provider, identity.subject)
    created = False
    if account is None:
        try:
            await quotas.consume_subject(
                session,
                ip_subject(ip_key, client.ip, moment.date().isoformat()),
                Quota.SIGNUPS_IP,
                signups_per_ip,
                now=moment,
            )
        except QuotaExceeded:
            raise QuotaExceeded(
                "Too many accounts created from this network today", code=ec.AUTH_SIGNUP_LIMIT
            ) from None
        account = (
            await session.execute(
                insert(Account).values(display_name=identity.display_name).returning(Account)
            )
        ).scalar_one()
        await _attach(session, account.id, identity.provider, identity.subject)
        created = True
        await publish(
            session,
            "account.created",
            {"account_id": str(account.id), "provider": identity.provider},
            aggregate_type="account",
            aggregate_id=account.id,
            actor=f"account:{account.id}",
        )
    elif identity.provider in IDENTITY_PROVIDERS:
        await session.execute(
            update(AccountIdentity)
            .where(
                AccountIdentity.provider == identity.provider,
                AccountIdentity.subject == identity.subject,
            )
            .values(last_used_at=moment)
        )
    if account.status == AccountStatus.BANNED.value:
        raise PermissionDenied("Account is banned", code=ec.ACC_BANNED, account_id=str(account.id))
    issued = await create_web_session(
        session, account.id, identity.provider, client, days=session_days, now=moment
    )
    return IssuedSession(
        issued.token, issued.session_id, issued.account_id, issued.expires_at, created
    )


async def create_web_session(
    session: AsyncSession,
    account_id: int,
    method: str,
    client: ClientInfo,
    *,
    days: int,
    now: datetime | None = None,
) -> IssuedSession:
    moment = _now(now)
    token = new_token(WEB_PREFIX)
    expires = moment + timedelta(days=days)
    row = AuthSession(
        account_id=account_id,
        kind=SessionKind.WEB.value,
        token_hash=digest(token),
        method=method,
        user_agent=client.short_agent,
        created_at=moment,
        last_seen_at=moment,
        expires_at=expires,
    )
    session.add(row)
    await session.flush()
    await publish(
        session,
        "auth.signed_in",
        {"account_id": str(account_id), "session_id": str(row.id), "method": method},
        aggregate_type="account",
        aggregate_id=account_id,
        actor=f"account:{account_id}",
    )
    return IssuedSession(token, row.id, account_id, expires)


async def load_session(
    session: AsyncSession,
    token: str,
    kind: SessionKind,
    *,
    now: datetime | None = None,
    touch: bool = True,
) -> AuthSession | None:
    """A live session of this kind (not revoked, not expired), or None. ``last_seen_at``
    is refreshed at most once a minute (no write per request)."""
    moment = _now(now)
    row = await session.scalar(
        select(AuthSession).where(
            AuthSession.token_hash == digest(token),
            AuthSession.kind == kind.value,
            AuthSession.revoked_at.is_(None),
            AuthSession.expires_at > moment,
        )
    )
    if row is not None and touch and moment - row.last_seen_at > _SEEN_THROTTLE:
        await session.execute(
            update(AuthSession).where(AuthSession.id == row.id).values(last_seen_at=moment)
        )
    return row


def _web_session_id(actor: Actor) -> int:
    if actor.kind is not ActorKind.ACCOUNT or actor.channel != "web" or not actor.session_id:
        raise Unauthenticated("A website session is required", code=ec.AUTH_SESSION_INVALID)
    return actor.session_id


async def require_recent_login(
    session: AsyncSession, actor: Actor, recent_seconds: int, *, now: datetime | None = None
) -> AuthSession:
    """The actor's web session, created less than ``recent_seconds`` ago."""
    row = await session.get(AuthSession, _web_session_id(actor))
    if row is None or row.created_at < _now(now) - timedelta(seconds=recent_seconds):
        raise Unauthenticated("A recent sign-in is required", code=ec.AUTH_RECENT_LOGIN_REQUIRED)
    return row


async def revoke_session(
    session: AsyncSession, actor: Actor, session_id: int, *, now: datetime | None = None
) -> None:
    """Sign out of a session (one's own; children such as a secure session go too)."""
    account_id = actor.account_id
    row = await session.get(AuthSession, session_id)
    if row is None or account_id is None or row.account_id != account_id:
        raise NotFound("Session not found", code=ec.AUTH_SESSION_INVALID)
    moment = _now(now)
    await session.execute(
        update(AuthSession)
        .where(
            (AuthSession.id == session_id) | (AuthSession.parent_id == session_id),
            AuthSession.revoked_at.is_(None),
        )
        .values(revoked_at=moment)
    )
    await publish(
        session,
        "auth.session_revoked",
        {"account_id": str(account_id), "session_id": str(session_id), "kind": row.kind},
        aggregate_type="account",
        aggregate_id=account_id,
        actor=actor.label,
    )


async def list_sessions(session: AsyncSession, actor: Actor) -> list[AuthSession]:
    account_id = actor.account_id
    if account_id is None:
        raise Unauthenticated("Sign-in required", code=ec.AUTH_SESSION_INVALID)
    rows = await session.scalars(
        select(AuthSession)
        .where(
            AuthSession.account_id == account_id,
            AuthSession.revoked_at.is_(None),
            AuthSession.expires_at > func.now(),
        )
        .order_by(AuthSession.id.desc())
        .limit(100)
    )
    return list(rows)


# --- External providers ------------------------------------------------------------------


async def start_login(
    session: AsyncSession,
    provider: str,
    *,
    redirect_uri: str,
    return_to: str,
    actor: Actor | None = None,
    link: bool = False,
    recent_seconds: int = 600,
) -> tuple[str, AuthorizationRequest]:
    """Prepare a sign-in (or a link to the current account) through a provider: state,
    PKCE verifier and nonce stay server-side."""
    account_id = None
    if link:
        if actor is None:
            raise Unauthenticated("Sign-in required", code=ec.AUTH_SESSION_INVALID)
        await require_recent_login(session, actor, recent_seconds)
        account_id = actor.account_id
    verifier = secrets.token_urlsafe(48)
    nonce = secrets.token_urlsafe(16)
    handle = await create_challenge(
        session,
        ChallengePurpose.OAUTH_LOGIN,
        account_id=account_id,
        data={
            "provider": provider,
            "verifier": verifier,
            "nonce": nonce,
            "return_to": return_to,
            "intent": "link" if link else "login",
        },
    )
    return handle, AuthorizationRequest(handle, verifier, nonce, redirect_uri)


async def take_login(
    session: AsyncSession, provider: str, state: str | None, redirect_uri: str
) -> PendingLogin:
    row = await take_challenge(session, state, ChallengePurpose.OAUTH_LOGIN)
    data = row.data
    if data.get("provider") != provider:
        raise InvalidInput("Provider mismatch", code=ec.AUTH_CHALLENGE_INVALID)
    request = AuthorizationRequest(
        state or "", str(data["verifier"]), str(data["nonce"]), redirect_uri
    )
    return PendingLogin(
        provider, request, str(data["return_to"]), str(data["intent"]), row.account_id
    )


async def link_identity(
    session: AsyncSession, account_id: int, identity: ExternalIdentity, *, actor_label: str
) -> None:
    """Link an external identity to an account; one identity belongs to one account."""
    await session.execute(
        select(
            func.pg_advisory_xact_lock(
                func.hashtext(f"identity:{identity.provider}:{identity.subject}")
            )
        )
    )
    owner = await find_account(session, identity.provider, identity.subject)
    if owner is not None:
        if owner.id == account_id:
            return
        raise Conflict(
            "This identity is already linked to another account",
            code=ec.AUTH_IDENTITY_TAKEN,
            provider=identity.provider,
        )
    await _attach(session, account_id, identity.provider, identity.subject)
    await publish(
        session,
        "auth.identity_linked",
        {"account_id": str(account_id), "provider": identity.provider},
        aggregate_type="account",
        aggregate_id=account_id,
        actor=actor_label,
    )


@dataclass(frozen=True, slots=True)
class SignInMethod:
    kind: str  # provider name, or "passkey"
    id: str
    label: str | None
    created_at: datetime


async def list_methods(session: AsyncSession, account_id: int) -> list[SignInMethod]:
    out: list[SignInMethod] = []
    for link in await session.scalars(
        select(AccountLink).where(AccountLink.account_id == account_id)
    ):
        out.append(SignInMethod(link.provider, str(link.id), None, link.created_at))
    for ident in await session.scalars(
        select(AccountIdentity).where(AccountIdentity.account_id == account_id)
    ):
        label = ident.subject if ident.provider == IdentityProvider.EMAIL.value else None
        out.append(SignInMethod(ident.provider, str(ident.id), label, ident.created_at))
    for cred in await session.scalars(
        select(WebAuthnCredential).where(
            WebAuthnCredential.account_id == account_id, WebAuthnCredential.discoverable
        )
    ):
        out.append(SignInMethod("passkey", str(cred.id), cred.name, cred.created_at))
    return out


async def unlink_method(
    session: AsyncSession,
    actor: Actor,
    kind: str,
    method_id: int,
    *,
    recent_seconds: int,
) -> None:
    """Remove a sign-in method (recent sign-in; never the last one)."""
    await require_recent_login(session, actor, recent_seconds)
    account_id = int(actor.id or 0)
    await session.execute(
        select(func.pg_advisory_xact_lock(func.hashtext(f"account:methods:{account_id}")))
    )
    methods = await list_methods(session, account_id)
    if not any(m.kind == kind and m.id == str(method_id) for m in methods):
        raise NotFound("Sign-in method not found", code=ec.GEN_NOT_FOUND)
    if len(methods) <= 1:
        raise Conflict("The last sign-in method cannot be removed", code=ec.AUTH_LAST_METHOD)
    if kind in LINK_PROVIDERS:
        await session.execute(delete(AccountLink).where(AccountLink.id == method_id))
    elif kind == "passkey":
        await session.execute(
            update(WebAuthnCredential)
            .where(WebAuthnCredential.id == method_id)
            .values(discoverable=False)
        )
    else:
        await session.execute(delete(AccountIdentity).where(AccountIdentity.id == method_id))
    await publish(
        session,
        "auth.identity_unlinked",
        {"account_id": str(account_id), "provider": kind},
        aggregate_type="account",
        aggregate_id=account_id,
        actor=actor.label,
    )


# --- E-mail links --------------------------------------------------------------------


async def start_email_login(
    session: AsyncSession,
    raw_email: str,
    *,
    return_to: str,
    client: ClientInfo,
    ip_key: str | None,
    per_ip: int,
    now: datetime | None = None,
) -> tuple[str, str]:
    """Create a sign-in link for an address: returns (address, link handle)."""
    email = normalize_email(raw_email)
    if email is None:
        raise InvalidInput("Invalid e-mail address", code=ec.GEN_INVALID_INPUT)
    if is_disposable(email):
        raise InvalidInput("Disposable e-mail addresses are refused", code=ec.AUTH_DISPOSABLE_EMAIL)
    moment = _now(now)
    try:
        await quotas.consume_subject(
            session,
            ip_subject(ip_key, client.ip, moment.date().isoformat()),
            Quota.EMAIL_LINKS,
            per_ip,
            now=moment,
        )
    except QuotaExceeded:
        raise QuotaExceeded(
            "Too many sign-in links requested", code=ec.AUTH_TOO_MANY_ATTEMPTS
        ) from None
    handle = await create_challenge(
        session,
        ChallengePurpose.EMAIL_LOGIN,
        ttl=EMAIL_LINK_TTL,
        data={"email": email, "return_to": return_to},
        now=moment,
    )
    return email, handle


async def finish_email_login(
    session: AsyncSession, handle: str, client: ClientInfo, **kwargs: Any
) -> tuple[IssuedSession, str]:
    row = await take_challenge(session, handle, ChallengePurpose.EMAIL_LOGIN)
    email = str(row.data["email"])
    issued = await sign_in_with_identity(
        session, ExternalIdentity(IdentityProvider.EMAIL.value, email), client, **kwargs
    )
    return issued, str(row.data.get("return_to") or "")


# --- Passkey sign-in -----------------------------------------------------------------


async def passkey_login_options(
    session: AsyncSession, rp: passkeys.RelyingParty
) -> tuple[str, dict[str, Any]]:
    challenge = secrets.token_bytes(32)
    options = passkeys.authentication_options(
        rp, challenge=challenge, allow=[], user_verification=True
    )
    handle = await create_challenge(
        session, ChallengePurpose.WEBAUTHN_LOGIN, ttl=timedelta(minutes=5), challenge=challenge
    )
    return handle, options


async def passkey_login(
    session: AsyncSession,
    rp: passkeys.RelyingParty,
    handle: str,
    credential: dict[str, Any],
    client: ClientInfo,
    *,
    session_days: int,
) -> IssuedSession:
    row = await take_challenge(session, handle, ChallengePurpose.WEBAUTHN_LOGIN)
    cred = await session.scalar(
        select(WebAuthnCredential)
        .where(
            WebAuthnCredential.credential_id == passkeys.credential_id_of(credential),
            WebAuthnCredential.discoverable,
        )
        .with_for_update()
    )
    if cred is None or row.challenge is None:
        raise Unauthenticated("Unknown passkey", code=ec.AUTH_FACTOR_REJECTED)
    count = passkeys.verify_assertion(
        rp,
        credential,
        challenge=row.challenge,
        public_key=cred.public_key,
        sign_count=cred.sign_count,
        user_verification=True,
    )
    moment = datetime.now(UTC)
    cred.sign_count = count
    cred.last_used_at = moment
    account = await session.get(Account, cred.account_id)
    if account is None or account.status == AccountStatus.BANNED.value:
        raise PermissionDenied("Account is banned", code=ec.ACC_BANNED)
    return await create_web_session(
        session, cred.account_id, "passkey", client, days=session_days, now=moment
    )


def provider_list(configured: Collection[str], *, email: bool, passkey: bool) -> list[str]:
    out = sorted(configured)
    if email:
        out.append("email")
    if passkey:
        out.append("passkey")
    return out
