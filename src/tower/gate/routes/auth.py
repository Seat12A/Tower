"""Sign-in, sessions, sign-in methods, second factors and secure sessions (docs/auth.md).

Second factors and secure sessions are website-only: they need the session cookie."""

from __future__ import annotations

import html
from datetime import datetime
from typing import Annotated, Any, Literal
from urllib.parse import urlencode

from fastapi import APIRouter, Path, Query, Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import Field

from tower.core.auth import passkeys
from tower.core.config import Settings
from tower.core.domain import error_codes as ec
from tower.core.domain.auth import safe_return_to
from tower.core.domain.errors import DomainError, NotFound, Unauthenticated
from tower.core.domain.security import Actor, ActorKind
from tower.core.errors import capture
from tower.core.usecases import factors, signin
from tower.gate.api_model import ApiModel
from tower.gate.cookies import clear_cookies, form_fields, set_secure_cookie, set_web_cookie
from tower.gate.deps import ActorDep, DbDep, ReadSession, WriteSession
from tower.gate.ratelimit import client_ip

router = APIRouter(prefix="/v1/auth", tags=["auth"])


# --- Helpers -------------------------------------------------------------------------


def _settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def _client(request: Request) -> signin.ClientInfo:
    return signin.ClientInfo(request.headers.get("user-agent"), client_ip(request))


def _rp(settings: Settings) -> passkeys.RelyingParty:
    return passkeys.RelyingParty(
        settings.webauthn_rp_id, settings.webauthn_rp_name, tuple(settings.webauthn_origin_list)
    )


def _cfg(settings: Settings) -> factors.FactorSettings:
    key = settings.auth_encryption_key
    return factors.FactorSettings(
        rp=_rp(settings),
        encryption_key=key.get_secret_value() if key else None,
        recent_seconds=settings.auth_recent_login_seconds,
        failures_per_day=settings.auth_factor_failures_per_day,
        policy=settings.secure_policy,
    )


def _ip_key(settings: Settings) -> str | None:
    key = settings.auth_encryption_key
    return key.get_secret_value() if key else None


def _providers(request: Request) -> dict[str, Any]:
    providers = getattr(request.app.state, "identity_providers", None)
    if providers is None:
        from tower.core.adapters.identity_providers import build_providers

        providers = build_providers(_settings(request))
        request.app.state.identity_providers = providers
    return providers


def _provider(request: Request, name: str) -> Any:
    provider = _providers(request).get(name)
    if provider is None:
        raise NotFound("Sign-in method not configured", code=ec.AUTH_PROVIDER_UNAVAILABLE)
    return provider


def _public(settings: Settings, path: str) -> str:
    if not settings.public_url:
        raise DomainError("TOWER_PUBLIC_URL is not set", code=ec.AUTH_NOT_CONFIGURED)
    return settings.public_url.rstrip("/") + path


def _return_to(settings: Settings, url: str | None) -> str:
    default = settings.web_url or "/"
    return safe_return_to(url, settings.web_origin_set, default)


def _with_error(url: str, code: str) -> str:
    return f"{url}{'&' if '?' in url else '?'}{urlencode({'error': code})}"


def _session_kwargs(settings: Settings) -> dict[str, Any]:
    return {
        "session_days": settings.auth_session_days,
        "signups_per_ip": settings.auth_signups_per_ip_per_day,
        "ip_key": _ip_key(settings),
    }


def _require_person(actor: Actor) -> int:
    if actor.kind is not ActorKind.ACCOUNT or actor.account_id is None:
        raise Unauthenticated("Sign-in required", code=ec.AUTH_SESSION_INVALID)
    return actor.account_id


# --- Schemas ---------------------------------------------------------------------------


class ProvidersOut(ApiModel):
    methods: list[str]


class SessionOut(ApiModel):
    id: str
    kind: str
    method: str | None
    factor: str | None
    client_id: str | None
    user_agent: str | None
    created_at: datetime
    last_seen_at: datetime
    expires_at: datetime
    current: bool = False


class CurrentSessionOut(ApiModel):
    account_id: str
    session_id: str
    channel: str | None
    secure: bool
    secure_factor: str | None
    critical_dormant: list[str]
    """Critical permissions held but needing a secure session."""


class MethodOut(ApiModel):
    kind: str
    id: str
    label: str | None
    created_at: datetime


class CeremonyOut(ApiModel):
    handle: str
    options: dict[str, Any]


class CeremonyIn(ApiModel):
    handle: str
    credential: dict[str, Any]


class RegisterIn(CeremonyIn):
    name: str | None = Field(default=None, max_length=60)


class RegisterOptionsIn(ApiModel):
    passkey: bool = False
    """Discoverable credential usable to sign in without a username."""


class CredentialOut(ApiModel):
    id: str
    name: str | None
    passkey: bool
    ops_trusted: bool
    created_at: datetime
    last_used_at: datetime | None


class FactorsOut(ApiModel):
    credentials: list[CredentialOut]
    totp: bool
    recovery_codes_left: int


class TotpEnrollOut(ApiModel):
    otpauth_uri: str
    secret: str


class CodeIn(ApiModel):
    code: str = Field(min_length=6, max_length=20)


class RecoveryOut(ApiModel):
    recovery_codes: list[str]
    """Shown once: store them offline."""


class SecureOptionsOut(ApiModel):
    handle: str | None
    webauthn: dict[str, Any] | None
    totp: bool


class SecureOpenIn(ApiModel):
    handle: str | None = None
    credential: dict[str, Any] | None = None
    totp_code: str | None = Field(default=None, max_length=10)
    recovery_code: str | None = Field(default=None, max_length=40)


class SecureOut(ApiModel):
    session_id: str
    factor: str
    expires_at: datetime
    presence_seconds: int
    idle_seconds: int


class PresenceOut(ApiModel):
    deadline: datetime


class ConfirmationIn(ApiModel):
    action: Literal["users:ban", "accounts:delete"]
    target: str = Field(min_length=1, max_length=64)


class EmailIn(ApiModel):
    email: str = Field(min_length=3, max_length=254)
    return_to: str | None = None


# --- Sign-in -----------------------------------------------------------------------------


@router.get("/providers", response_model=ProvidersOut, summary="Available sign-in methods")
async def providers(request: Request) -> ProvidersOut:
    settings = _settings(request)
    return ProvidersOut(
        methods=signin.provider_list(
            _providers(request),
            email=bool(settings.smtp_url and settings.smtp_from),
            passkey=bool(settings.webauthn_rp_id),
        )
    )


@router.get("/login/{provider}", summary="Start a sign-in (or a link) with a provider")
async def login(
    request: Request,
    db: DbDep,
    provider: str,
    return_to: str | None = None,
    link: bool = False,
) -> RedirectResponse:
    settings = _settings(request)
    impl = _provider(request, provider)
    actor = None
    if link:
        from tower.gate.deps import current_actor

        actor = await current_actor(request)
    async with db.transaction() as session:
        _, auth_request = await signin.start_login(
            session,
            provider,
            redirect_uri=_public(settings, f"/v1/auth/callback/{provider}"),
            return_to=_return_to(settings, return_to),
            actor=actor,
            link=link,
            recent_seconds=settings.auth_recent_login_seconds,
        )
    return RedirectResponse(impl.authorize_url(auth_request), status_code=302)


async def _callback(
    request: Request, db: DbDep, provider: str, code: str | None, state: str | None
) -> RedirectResponse:
    settings = _settings(request)
    impl = _provider(request, provider)
    redirect_uri = _public(settings, f"/v1/auth/callback/{provider}")
    async with db.transaction() as session:
        pending = await signin.take_login(session, provider, state, redirect_uri)
    if not code:
        return RedirectResponse(_with_error(pending.return_to, ec.AUTH_PROVIDER_FAILED.code), 302)
    from tower.core.ports.identity import ProviderError

    try:
        identity = await impl.exchange(code, pending.request)
    except ProviderError as exc:
        capture(ec.AUTH_PROVIDER_FAILED, exc, provider=provider)
        return RedirectResponse(_with_error(pending.return_to, ec.AUTH_PROVIDER_FAILED.code), 302)
    response = RedirectResponse(pending.return_to, status_code=302)
    try:
        async with db.transaction() as session:
            if pending.intent == "link" and pending.account_id is not None:
                await signin.link_identity(
                    session,
                    pending.account_id,
                    identity,
                    actor_label=f"account:{pending.account_id}",
                )
            else:
                issued = await signin.sign_in_with_identity(
                    session, identity, _client(request), **_session_kwargs(settings)
                )
                set_web_cookie(response, settings, issued.token)
    except DomainError as exc:
        return RedirectResponse(_with_error(pending.return_to, exc.code), 302)
    return response


@router.get("/callback/{provider}", include_in_schema=False)
async def callback_get(
    request: Request,
    db: DbDep,
    provider: str,
    code: str | None = None,
    state: str | None = None,
) -> RedirectResponse:
    return await _callback(request, db, provider, code, state)


@router.post("/callback/{provider}", include_in_schema=False)
async def callback_post(request: Request, db: DbDep, provider: str) -> RedirectResponse:
    """``response_mode=form_post`` (Apple)."""
    form = await form_fields(request)
    return await _callback(request, db, provider, form.get("code"), form.get("state"))


@router.post("/email", status_code=202, summary="Send a sign-in link by e-mail")
async def email_start(request: Request, db: DbDep, body: EmailIn) -> dict[str, str]:
    settings = _settings(request)
    if not (settings.smtp_url and settings.smtp_from):
        raise NotFound("E-mail sign-in is not configured", code=ec.AUTH_PROVIDER_UNAVAILABLE)
    async with db.transaction() as session:
        email, handle = await signin.start_email_login(
            session,
            body.email,
            return_to=_return_to(settings, body.return_to),
            client=_client(request),
            ip_key=_ip_key(settings),
            per_ip=20,
        )
    sender = getattr(request.app.state, "email_sender", None)
    if sender is None:
        from tower.core.adapters.smtp_email import SmtpEmailSender

        sender = SmtpEmailSender(settings.smtp_url.get_secret_value(), settings.smtp_from)
        request.app.state.email_sender = sender
    link = _public(settings, "/v1/auth/email/verify?" + urlencode({"token": handle}))
    try:
        await sender.send(
            email,
            "Seat 12A sign-in link",
            f"Open this link within 15 minutes to sign in to Seat 12A:\n\n{link}\n\n"
            "If you did not ask for it, ignore this message.",
        )
    except Exception as exc:
        capture(ec.AUTH_PROVIDER_FAILED, exc, provider="email")
    return {"status": "sent"}


@router.get("/email/verify", include_in_schema=False, response_class=HTMLResponse)
async def email_landing(token: str = Query(max_length=200)) -> HTMLResponse:
    """A page with a button: mail scanners that open links must not consume them."""
    safe = html.escape(token, quote=True)
    return HTMLResponse(
        "<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width'>"
        "<title>Seat 12A sign-in</title><form method=post action='/v1/auth/email/verify'>"
        f"<input type=hidden name=token value='{safe}'>"
        "<button type=submit>Sign in to Seat 12A</button></form>",
        headers={"Referrer-Policy": "no-referrer", "Cache-Control": "no-store"},
    )


@router.post("/email/verify", include_in_schema=False)
async def email_verify(request: Request, db: DbDep) -> RedirectResponse:
    settings = _settings(request)
    token = (await form_fields(request)).get("token", "")[:200]
    fallback = _return_to(settings, None)
    try:
        async with db.transaction() as session:
            issued, return_to = await signin.finish_email_login(
                session, token, _client(request), **_session_kwargs(settings)
            )
    except DomainError as exc:
        return RedirectResponse(_with_error(fallback, exc.code), 303)
    response = RedirectResponse(_return_to(settings, return_to), status_code=303)
    set_web_cookie(response, settings, issued.token)
    return response


@router.post("/passkey/options", response_model=CeremonyOut, summary="Passkey sign-in options")
async def passkey_options(request: Request, session: WriteSession) -> CeremonyOut:
    handle, options = await signin.passkey_login_options(session, _rp(_settings(request)))
    return CeremonyOut(handle=handle, options=options)


@router.post("/passkey", summary="Sign in with a passkey")
async def passkey_login(
    request: Request, db: DbDep, body: CeremonyIn, response: Response
) -> dict[str, str]:
    settings = _settings(request)
    async with db.transaction() as session:
        issued = await signin.passkey_login(
            session,
            _rp(settings),
            body.handle,
            body.credential,
            _client(request),
            session_days=settings.auth_session_days,
        )
    set_web_cookie(response, settings, issued.token)
    return {"account_id": str(issued.account_id)}


# --- Sessions -----------------------------------------------------------------------------


@router.get("/session", response_model=CurrentSessionOut, summary="Current session")
async def current(actor: ActorDep) -> CurrentSessionOut:
    account_id = _require_person(actor)
    return CurrentSessionOut(
        account_id=str(account_id),
        session_id=str(actor.session_id or ""),
        channel=actor.channel,
        secure=actor.secure,
        secure_factor=actor.secure_factor,
        critical_dormant=sorted(p.value for p in actor.dormant),
    )


@router.post("/logout", status_code=204, summary="Sign out of this session")
async def logout(
    request: Request, actor: ActorDep, session: WriteSession, response: Response
) -> Response:
    if actor.session_id is not None and actor.channel == "web":
        await signin.revoke_session(session, actor, actor.session_id)
    clear_cookies(response, _settings(request))
    response.status_code = 204
    return response


@router.get("/sessions", response_model=list[SessionOut], summary="My open sessions")
async def sessions(actor: ActorDep, session: ReadSession) -> list[SessionOut]:
    rows = await signin.list_sessions(session, actor)
    return [
        SessionOut(
            id=str(r.id),
            kind=r.kind,
            method=r.method,
            factor=r.factor,
            client_id=r.client_id,
            user_agent=r.user_agent,
            created_at=r.created_at,
            last_seen_at=r.last_seen_at,
            expires_at=r.expires_at,
            current=r.id == actor.session_id,
        )
        for r in rows
    ]


@router.delete("/sessions/{session_id}", status_code=204, summary="Revoke one of my sessions")
async def revoke(
    actor: ActorDep, session: WriteSession, session_id: Annotated[int, Path(ge=1)]
) -> Response:
    await signin.revoke_session(session, actor, session_id)
    return Response(status_code=204)


# --- Sign-in methods --------------------------------------------------------------------


@router.get("/methods", response_model=list[MethodOut], summary="My sign-in methods")
async def methods(actor: ActorDep, session: ReadSession) -> list[MethodOut]:
    account_id = _require_person(actor)
    return [
        MethodOut(kind=m.kind, id=m.id, label=m.label, created_at=m.created_at)
        for m in await signin.list_methods(session, account_id)
    ]


@router.delete("/methods/{kind}/{method_id}", status_code=204, summary="Remove a method")
async def unlink(
    request: Request,
    actor: ActorDep,
    session: WriteSession,
    kind: str,
    method_id: Annotated[int, Path(ge=1)],
) -> Response:
    await signin.unlink_method(
        session,
        actor,
        kind,
        method_id,
        recent_seconds=_settings(request).auth_recent_login_seconds,
    )
    return Response(status_code=204)


# --- Second factors -----------------------------------------------------------------------


@router.get("/factors", response_model=FactorsOut, summary="My second factors")
async def factor_status(actor: ActorDep, session: ReadSession) -> FactorsOut:
    st = await factors.status(session, actor)
    return FactorsOut(
        credentials=[
            CredentialOut(
                id=str(c.id),
                name=c.name,
                passkey=c.discoverable,
                ops_trusted=c.ops_mac is not None,
                created_at=c.created_at,
                last_used_at=c.last_used_at,
            )
            for c in st.credentials
        ],
        totp=st.totp,
        recovery_codes_left=st.recovery_left,
    )


@router.post("/webauthn/options", response_model=CeremonyOut, summary="Register a key: options")
async def webauthn_options(
    request: Request, actor: ActorDep, session: WriteSession, body: RegisterOptionsIn
) -> CeremonyOut:
    handle, options = await factors.webauthn_register_options(
        session, actor, _cfg(_settings(request)), passkey=body.passkey
    )
    return CeremonyOut(handle=handle, options=options)


@router.post("/webauthn", status_code=201, summary="Register a security key or passkey")
async def webauthn_register(
    request: Request, actor: ActorDep, session: WriteSession, body: RegisterIn
) -> dict[str, str]:
    cred = await factors.webauthn_register(
        session, actor, _cfg(_settings(request)), body.handle, body.credential, body.name
    )
    return {"id": str(cred.id)}


@router.delete("/webauthn/{credential_id}", status_code=204, summary="Remove a key")
async def webauthn_remove(
    actor: ActorDep, session: WriteSession, credential_id: Annotated[int, Path(ge=1)]
) -> Response:
    await factors.remove_credential(session, actor, credential_id)
    return Response(status_code=204)


@router.post("/totp", response_model=TotpEnrollOut, summary="Start authenticator-app setup")
async def totp_enroll(request: Request, actor: ActorDep, session: WriteSession) -> TotpEnrollOut:
    uri, secret = await factors.totp_enroll(session, actor, _cfg(_settings(request)))
    return TotpEnrollOut(otpauth_uri=uri, secret=secret)


@router.post("/totp/confirm", response_model=RecoveryOut, summary="Activate the app")
async def totp_confirm(
    request: Request, actor: ActorDep, session: WriteSession, body: CodeIn
) -> RecoveryOut:
    codes = await factors.totp_confirm(session, actor, _cfg(_settings(request)), body.code)
    return RecoveryOut(recovery_codes=codes)


@router.delete("/totp", status_code=204, summary="Remove the authenticator app")
async def totp_remove(actor: ActorDep, session: WriteSession) -> Response:
    await factors.totp_remove(session, actor)
    return Response(status_code=204)


@router.post("/recovery-codes", response_model=RecoveryOut, summary="New recovery codes")
async def recovery_codes(actor: ActorDep, session: WriteSession) -> RecoveryOut:
    return RecoveryOut(recovery_codes=await factors.regenerate_recovery_codes(session, actor))


# --- Secure session -------------------------------------------------------------------------


@router.post("/secure/options", response_model=SecureOptionsOut, summary="Secure session options")
async def secure_options(
    request: Request, actor: ActorDep, session: WriteSession
) -> SecureOptionsOut:
    handle, options, totp = await factors.secure_options(session, actor, _cfg(_settings(request)))
    return SecureOptionsOut(handle=handle, webauthn=options, totp=totp)


@router.post("/secure", response_model=SecureOut, summary="Open a secure session")
async def secure_open(
    request: Request, actor: ActorDep, session: WriteSession, body: SecureOpenIn, response: Response
) -> SecureOut:
    settings = _settings(request)
    token, row = await factors.open_secure(
        session,
        actor,
        _cfg(settings),
        _client(request),
        handle=body.handle,
        credential=body.credential,
        totp_code=body.totp_code,
        recovery_code=body.recovery_code,
    )
    set_secure_cookie(response, settings, token)
    return SecureOut(
        session_id=str(row.id),
        factor=row.factor or "",
        expires_at=row.expires_at,
        presence_seconds=settings.auth_secure_presence_seconds,
        idle_seconds=settings.auth_secure_idle_seconds,
    )


@router.post("/secure/presence", response_model=PresenceOut, summary="Window presence signal")
async def secure_presence(request: Request, actor: ActorDep, session: WriteSession) -> PresenceOut:
    deadline = await factors.presence(session, actor, _settings(request).secure_policy)
    return PresenceOut(deadline=deadline)


@router.delete("/secure", status_code=204, summary="Close the secure session")
async def secure_close(
    request: Request, actor: ActorDep, session: WriteSession, response: Response
) -> Response:
    await factors.close_secure(session, actor)
    clear_cookies(response, _settings(request), secure_only=True)
    response.status_code = 204
    return response


@router.post("/confirmations", response_model=CeremonyOut, summary="Confirm an action by key")
async def confirmation(
    request: Request, actor: ActorDep, session: WriteSession, body: ConfirmationIn
) -> CeremonyOut:
    handle, options = await factors.confirmation_options(
        session, actor, _cfg(_settings(request)), body.action, body.target
    )
    return CeremonyOut(handle=handle, options=options)
