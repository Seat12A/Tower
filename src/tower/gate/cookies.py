"""Session cookies of the website: ``HttpOnly``, ``Secure``, ``SameSite``.

The secure-session cookie has no lifetime (session cookie) and ``SameSite=Strict``;
since browsers restore session cookies, the server also requires a presence signal."""

from __future__ import annotations

from starlette.requests import Request
from starlette.responses import Response

from tower.core.config import Settings
from tower.core.domain import error_codes as ec
from tower.core.domain.auth import origin_of
from tower.core.domain.errors import InvalidInput, PermissionDenied

WEB_COOKIE = "t12a_session"
SECURE_COOKIE = "t12a_secure"
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def set_web_cookie(response: Response, settings: Settings, token: str) -> None:
    response.set_cookie(
        WEB_COOKIE,
        token,
        max_age=settings.auth_session_days * 86_400,
        path="/",
        domain=settings.auth_cookie_domain or None,
        secure=settings.auth_cookie_secure,
        httponly=True,
        samesite="lax",  # sent on the top-level return from a sign-in provider
    )


def set_secure_cookie(response: Response, settings: Settings, token: str) -> None:
    response.set_cookie(
        SECURE_COOKIE,
        token,
        path="/",
        domain=settings.auth_cookie_domain or None,
        secure=settings.auth_cookie_secure,
        httponly=True,
        samesite="strict",
    )


def clear_cookies(response: Response, settings: Settings, *, secure_only: bool = False) -> None:
    names = (SECURE_COOKIE,) if secure_only else (WEB_COOKIE, SECURE_COOKIE)
    for name in names:
        response.delete_cookie(
            name,
            path="/",
            domain=settings.auth_cookie_domain or None,
            secure=settings.auth_cookie_secure,
            httponly=True,
        )


def check_origin(method: str, origin: str | None, referer: str | None, settings: Settings) -> None:
    """Cookie-authenticated writes must come from a trusted website origin (or gate's own
    pages): defence in depth on top of SameSite."""
    if method.upper() in SAFE_METHODS:
        return
    allowed = set(settings.web_origin_set)
    if settings.public_url:
        allowed.add(origin_of(settings.public_url))
    source = origin or (origin_of(referer) if referer else None)
    if source is None or source.rstrip("/").lower() not in allowed:
        raise PermissionDenied(
            "Untrusted request origin", code=ec.AUTH_BAD_ORIGIN, origin=source or "none"
        )


async def form_fields(request: Request, *, limit: int = 16_384) -> dict[str, str]:
    """``application/x-www-form-urlencoded`` body (OAuth token endpoint, consent page,
    e-mail link, Apple form_post), size-capped; no multipart parser needed."""
    from urllib.parse import parse_qsl

    body = await request.body()
    if len(body) > limit:
        raise InvalidInput("Form too large", code=ec.GEN_INVALID_INPUT)
    pairs = parse_qsl(body.decode("utf-8", errors="replace"), keep_blank_values=True)
    return dict(pairs)
