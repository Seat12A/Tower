"""OAuth 2.1 authorization server endpoints and discovery documents (docs/auth.md).

Responses of ``/oauth/token``, ``/oauth/register`` and ``/oauth/revoke`` follow the
OAuth error format (``error``, ``error_description``) expected by clients."""

from __future__ import annotations

import html
from typing import Any
from urllib.parse import urlencode, urlsplit

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response

from tower.core.config import Settings
from tower.core.domain import error_codes as ec
from tower.core.domain.errors import DomainError
from tower.core.usecases import oauth as uc
from tower.gate.cookies import WEB_COOKIE, check_origin, form_fields
from tower.gate.deps import DbDep

router = APIRouter(tags=["oauth"])

_NO_STORE = {"Cache-Control": "no-store", "Pragma": "no-cache"}
_PAGE_HEADERS = {
    **_NO_STORE,
    "X-Frame-Options": "DENY",
    "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; "
    "form-action 'self'; frame-ancestors 'none'",
    # Not no-referrer: browsers then send "Origin: null" with the consent form POST,
    # which check_origin rejects. same-origin still leaks nothing to other sites.
    "Referrer-Policy": "same-origin",
}


def _settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def _issuer(settings: Settings) -> str:
    if not settings.public_url:
        raise DomainError("TOWER_PUBLIC_URL is not set", code=ec.AUTH_NOT_CONFIGURED)
    return settings.public_url.rstrip("/")


def _resources(settings: Settings) -> frozenset[str]:
    base = _issuer(settings)
    return frozenset({base, f"{base}/mcp"})


def _fetcher(request: Request) -> Any:
    fetcher = getattr(request.app.state, "cimd_fetcher", None)
    if fetcher is None:
        from tower.core.adapters.http_fetcher import HttpFetcher

        fetcher = HttpFetcher(user_agent="12A-Tower-OAuth/1.0", timeout=5.0, max_bytes=5_000)
        request.app.state.cimd_fetcher = fetcher
    return fetcher


def _oauth_error(exc: uc.OAuthError, status: int = 400) -> JSONResponse:
    if exc.error == "invalid_client":
        status = 401
    return JSONResponse(
        {"error": exc.error, "error_description": exc.description},
        status_code=status,
        headers=_NO_STORE,
    )


def _form_source(redirect_uri: str) -> str | None:
    """CSP source for the client's redirect URI: browsers apply form-action to the
    redirect that follows the consent form, so 'self' alone blocks the way back."""
    parts = urlsplit(redirect_uri)
    source = f"{parts.scheme}://{parts.netloc}" if parts.netloc else f"{parts.scheme}:"
    if not parts.scheme or any(c in source for c in " ;,'\"\\"):
        return None
    return source.lower()


def _page(title: str, body: str, status: int = 200, *, redirect_uri: str = "") -> HTMLResponse:
    headers = _PAGE_HEADERS
    source = _form_source(redirect_uri) if redirect_uri else None
    if source:
        csp = headers["Content-Security-Policy"].replace(
            "form-action 'self'", f"form-action 'self' {source}"
        )
        headers = {**headers, "Content-Security-Policy": csp}
    return HTMLResponse(
        "<!doctype html><html lang=en><meta charset=utf-8>"
        "<meta name=viewport content='width=device-width'>"
        f"<title>{html.escape(title)}</title>"
        "<body style='font-family:system-ui;max-width:32rem;margin:3rem auto;padding:0 1rem'>"
        f"<h1 style='font-size:1.3rem'>{html.escape(title)}</h1>{body}</body></html>",
        status_code=status,
        headers=headers,
    )


def _redirect(uri: str, params: dict[str, str | None]) -> RedirectResponse:
    clean = {k: v for k, v in params.items() if v is not None}
    return RedirectResponse(f"{uri}{'&' if '?' in uri else '?'}{urlencode(clean)}", status_code=302)


# --- Discovery ---------------------------------------------------------------------------


@router.get("/.well-known/oauth-authorization-server", include_in_schema=False)
async def server_metadata(request: Request) -> JSONResponse:
    """RFC 8414."""
    issuer = _issuer(_settings(request))
    return JSONResponse(
        {
            "issuer": issuer,
            "authorization_endpoint": f"{issuer}/oauth/authorize",
            "token_endpoint": f"{issuer}/oauth/token",
            "registration_endpoint": f"{issuer}/oauth/register",
            "revocation_endpoint": f"{issuer}/oauth/revoke",
            "response_types_supported": ["code"],
            "response_modes_supported": ["query"],
            "grant_types_supported": ["authorization_code", "refresh_token"],
            "code_challenge_methods_supported": ["S256"],
            "token_endpoint_auth_methods_supported": ["none"],
            "revocation_endpoint_auth_methods_supported": ["none"],
            "scopes_supported": [uc.SCOPE],
            "client_id_metadata_document_supported": True,
            "authorization_response_iss_parameter_supported": True,
        }
    )


@router.get("/.well-known/oauth-protected-resource", include_in_schema=False)
@router.get("/.well-known/oauth-protected-resource/mcp", include_in_schema=False)
async def resource_metadata(request: Request) -> JSONResponse:
    """RFC 9728: the REST API and the MCP endpoint (session 6)."""
    issuer = _issuer(_settings(request))
    resource = f"{issuer}/mcp" if request.url.path.endswith("/mcp") else issuer
    return JSONResponse(
        {
            "resource": resource,
            "authorization_servers": [issuer],
            "bearer_methods_supported": ["header"],
            "scopes_supported": [uc.SCOPE],
        }
    )


# --- Registration (RFC 7591) ---------------------------------------------------------


@router.post("/oauth/register", include_in_schema=False)
async def register(request: Request, db: DbDep) -> JSONResponse:
    limiter = request.app.state.badge_limiter
    from tower.gate.ratelimit import client_ip

    if not limiter.allow(f"oauth-register:{client_ip(request)}"):
        return JSONResponse(
            {"error": "invalid_request", "error_description": "Too many registrations"},
            status_code=429,
        )
    try:
        body = await request.json()
    except ValueError:
        body = None
    if not isinstance(body, dict):
        return _oauth_error(
            uc.OAuthError(
                "invalid_client_metadata", "JSON object expected", code=ec.OAU_INVALID_REQUEST
            )
        )
    try:
        async with db.transaction() as session:
            client = await uc.register_client(session, body)
    except uc.OAuthError as exc:
        return _oauth_error(exc)
    return JSONResponse(
        {
            "client_id": client.client_id,
            "client_name": client.name,
            "redirect_uris": list(client.redirect_uris),
            "token_endpoint_auth_method": "none",
            "grant_types": ["authorization_code", "refresh_token"],
            "response_types": ["code"],
        },
        status_code=201,
        headers=_NO_STORE,
    )


# --- Authorization and consent -----------------------------------------------------------


@router.get("/oauth/authorize", include_in_schema=False, response_model=None)
async def authorize(request: Request, db: DbDep) -> Response:
    settings = _settings(request)
    q = request.query_params
    try:
        async with db.transaction() as session:
            client = await uc.resolve_client(session, q.get("client_id"), _fetcher(request))
            redirect_uri = uc.check_redirect(client, q.get("redirect_uri"))
    except uc.OAuthError as exc:
        # Never redirect to an unverified URI: show the error here.
        return _page("Authorization error", f"<p>{html.escape(exc.description)}</p>", 400)
    try:
        req = uc.check_authorize(
            client,
            redirect_uri,
            response_type=q.get("response_type"),
            code_challenge=q.get("code_challenge"),
            code_challenge_method=q.get("code_challenge_method"),
            state=q.get("state"),
            resource=q.get("resource"),
            scope=q.get("scope"),
            resources=_resources(settings),
            default_resource=_issuer(settings),
        )
    except uc.OAuthError as exc:
        return _redirect(
            redirect_uri,
            {
                "error": exc.error,
                "error_description": exc.description,
                "state": q.get("state"),
                "iss": _issuer(settings),
            },
        )
    actor = None
    cookie = request.cookies.get(WEB_COOKIE)
    if cookie:
        try:
            actor = await request.app.state.resolver.resolve_web(cookie, None)
        except DomainError:
            actor = None
    if actor is None or actor.session_id is None or actor.account_id is None:
        here = str(request.url)
        links = "".join(
            f"<li><a href='/v1/auth/login/{html.escape(p)}?"
            f"{html.escape(urlencode({'return_to': here}))}'>{html.escape(p)}</a></li>"
            for p in sorted(getattr(request.app.state, "identity_providers", None) or {})
        )
        hint = f"<ul>{links}</ul>" if links else ""
        return _page(
            "Sign in to Seat 12A",
            "<p>Sign in on the Seat 12A website, then come back to this page.</p>" + hint,
        )
    async with db.transaction() as session:
        handle = await uc.pending_authorization(
            session, req, account_id=actor.account_id, session_id=actor.session_id
        )
    origin = html.escape(client.client_id if client.metadata_document else "dynamically registered")
    target = html.escape(redirect_uri.split("?")[0])
    return _page(
        "Authorize access",
        f"<p><b>{html.escape(client.name)}</b> ({origin}) asks to act on your behalf on "
        "Seat 12A with your permissions. Critical permissions are never available to "
        "applications.</p>"
        f"<p>You will be sent back to <code>{target}</code>.</p>"
        "<form method=post action='/oauth/authorize/decision'>"
        f"<input type=hidden name=handle value='{html.escape(handle, quote=True)}'>"
        "<button name=decision value=approve>Allow</button> "
        "<button name=decision value=deny>Deny</button></form>",
        redirect_uri=redirect_uri,
    )


@router.post("/oauth/authorize/decision", include_in_schema=False, response_model=None)
async def decision(request: Request, db: DbDep) -> Response:
    settings = _settings(request)
    form = await form_fields(request)
    handle, decision = form.get("handle", ""), form.get("decision", "")
    cookie = request.cookies.get(WEB_COOKIE)
    try:
        check_origin(
            "POST", request.headers.get("origin"), request.headers.get("referer"), settings
        )
        if not cookie:
            raise DomainError("Not signed in", code=ec.AUTH_SESSION_INVALID)
        actor = await request.app.state.resolver.resolve_web(cookie, None)
        async with db.transaction() as session:
            redirect_uri, state, code = await uc.decide(
                session, handle, session_id=actor.session_id, approve=decision == "approve"
            )
    except DomainError as exc:
        seen = exc.details.get("origin") if exc.error_code is ec.AUTH_BAD_ORIGIN else None
        hint = f" (received: <code>{html.escape(str(seen))}</code>)" if seen else ""
        return _page("Authorization error", f"<p>{html.escape(str(exc))}{hint}</p>", 400)
    params: dict[str, str | None] = {"state": state, "iss": _issuer(settings)}
    if code is None:
        params |= {"error": "access_denied", "error_description": "The person refused"}
    else:
        params["code"] = code
    return _redirect(redirect_uri, params)


# --- Tokens -------------------------------------------------------------------------------


@router.post("/oauth/token", include_in_schema=False)
async def token(request: Request, db: DbDep) -> JSONResponse:
    settings = _settings(request)
    form = await form_fields(request)

    def field(name: str) -> str | None:
        return form.get(name)

    grant = field("grant_type")
    kwargs = {
        "client_id": field("client_id"),
        "resource": field("resource"),
        "access_ttl": settings.oauth_access_ttl,
        "refresh_days": settings.oauth_refresh_days,
    }
    try:
        async with db.transaction() as session:
            result: uc.Tokens | uc.OAuthError | None
            if grant == "authorization_code":
                result = await uc.exchange_code(
                    session,
                    code=field("code"),
                    redirect_uri=field("redirect_uri"),
                    code_verifier=field("code_verifier"),
                    **kwargs,  # type: ignore[arg-type]
                )
            elif grant == "refresh_token":
                result = await uc.refresh(
                    session,
                    refresh_token=field("refresh_token"),
                    **kwargs,  # type: ignore[arg-type]
                )
            else:
                raise uc.OAuthError(
                    "unsupported_grant_type", "Unsupported grant_type", code=ec.OAU_UNSUPPORTED
                )
    except uc.OAuthError as exc:
        return _oauth_error(exc)
    if result is None:  # replayed refresh token: the family is now revoked
        return _oauth_error(
            uc.OAuthError("invalid_grant", "Refresh token revoked", code=ec.OAU_INVALID_GRANT)
        )
    if isinstance(result, uc.OAuthError):  # code spent by a failed attempt
        return _oauth_error(result)
    tokens = result
    return JSONResponse(
        {
            "access_token": tokens.access_token,
            "token_type": "Bearer",
            "expires_in": tokens.expires_in,
            "refresh_token": tokens.refresh_token,
            "scope": tokens.scope,
        },
        headers=_NO_STORE,
    )


@router.post("/oauth/revoke", include_in_schema=False)
async def revoke(request: Request, db: DbDep) -> Response:
    form = await form_fields(request)
    value = form.get("token")
    if value:
        async with db.transaction() as session:
            await uc.revoke(session, value)
    return Response(status_code=200, headers=_NO_STORE)
