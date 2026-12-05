"""OAuth 2.1 authorization server for the MCP and other clients (docs/auth.md, "Serveur
d'autorisation OAuth").

Public clients only (PKCE S256, no secret). A client is identified either by a Client ID
Metadata Document URL (preferred by the MCP specification of 2026-07-28) or by a
dynamic registration (RFC 7591, kept for older clients). Access tokens are opaque,
audience-bound (RFC 8707) and never carry critical permissions."""

from __future__ import annotations

import json
import secrets
import time
from collections import OrderedDict
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from tower.core.auth.secrets import ACCESS_PREFIX, REFRESH_PREFIX, digest, new_token
from tower.core.domain import error_codes as ec
from tower.core.domain.auth import (
    pkce_valid,
    redirect_uri_matches,
    valid_client_id_url,
    valid_redirect_uri,
)
from tower.core.domain.errors import InvalidInput
from tower.core.events.outbox import publish
from tower.core.models.login import AuthSession, ChallengePurpose, OAuthClient, SessionKind
from tower.core.ports.web import FetchError, WebFetcher
from tower.core.usecases.signin import create_challenge, take_challenge

CODE_TTL = timedelta(seconds=60)
AUTHORIZE_TTL = timedelta(minutes=10)
SCOPE = "tower"
_CIMD_MAX_BYTES = 5_000
_CIMD_TTL = 3600.0
_CIMD_CACHE_SIZE = 256


class OAuthError(InvalidInput):
    """Error returned in the RFC 6749 format (``error`` field)."""

    def __init__(self, error: str, description: str, *, code: ec.ErrorCode) -> None:
        super().__init__(description, code=code)
        self.error = error
        self.description = description


@dataclass(frozen=True, slots=True)
class Client:
    client_id: str
    name: str
    redirect_uris: tuple[str, ...]
    metadata_document: bool


_cimd_cache: OrderedDict[str, tuple[float, Client]] = OrderedDict()


def _bad_request(description: str) -> OAuthError:
    return OAuthError("invalid_request", description, code=ec.OAU_INVALID_REQUEST)


def _validate_metadata(meta: dict[str, Any]) -> tuple[str, tuple[str, ...]]:
    uris = meta.get("redirect_uris")
    if not isinstance(uris, list) or not 1 <= len(uris) <= 10:
        raise OAuthError(
            "invalid_redirect_uri", "1 to 10 redirect_uris are required", code=ec.OAU_BAD_REDIRECT
        )
    if not all(isinstance(u, str) and valid_redirect_uri(u) for u in uris):
        raise OAuthError(
            "invalid_redirect_uri", "Redirect URI not allowed", code=ec.OAU_BAD_REDIRECT
        )
    method = meta.get("token_endpoint_auth_method", "none")
    if method != "none":
        raise OAuthError(
            "invalid_client_metadata",
            "Only public clients (token_endpoint_auth_method=none) are supported",
            code=ec.OAU_UNSUPPORTED,
        )
    # Extra grant types are ignored rather than refused: a Client ID Metadata Document
    # is shared by every server a client talks to (Claude declares jwt-bearer), and the
    # token endpoint only ever honours authorization_code and refresh_token.
    grants = meta.get("grant_types", ["authorization_code"])
    if not isinstance(grants, list) or "authorization_code" not in grants:
        raise OAuthError(
            "invalid_client_metadata", "Unsupported grant_types", code=ec.OAU_UNSUPPORTED
        )
    responses = meta.get("response_types", ["code"])
    if responses != ["code"]:
        raise OAuthError(
            "invalid_client_metadata", "Only response_types=[code]", code=ec.OAU_UNSUPPORTED
        )
    name = meta.get("client_name")
    clean = name.strip()[:100] if isinstance(name, str) and name.strip() else "Unnamed client"
    return clean, tuple(uris)


async def register_client(session: AsyncSession, metadata: dict[str, Any]) -> Client:
    """Dynamic Client Registration (RFC 7591); deprecated by the MCP specification but
    still used by some clients."""
    name, uris = _validate_metadata(metadata)
    client_id = "t12c_" + secrets.token_urlsafe(18)
    session.add(OAuthClient(client_id=client_id, name=name, redirect_uris=list(uris)))
    await session.flush()
    await publish(
        session,
        "oauth.client_registered",
        {"client_id": client_id, "name": name},
        aggregate_type="oauth_client",
        aggregate_id=client_id,
        actor="anonymous",
    )
    return Client(client_id, name, uris, False)


async def resolve_client(
    session: AsyncSession, client_id: str | None, fetcher: WebFetcher | None
) -> Client:
    if not client_id:
        raise OAuthError("invalid_client", "client_id is required", code=ec.OAU_INVALID_CLIENT)
    if client_id.startswith("https://"):
        return await _metadata_client(session, client_id, fetcher)
    row = await session.scalar(select(OAuthClient).where(OAuthClient.client_id == client_id))
    if row is None:
        raise OAuthError("invalid_client", "Unknown client", code=ec.OAU_INVALID_CLIENT)
    return Client(row.client_id, row.name, tuple(row.redirect_uris), False)


async def _metadata_client(session: AsyncSession, url: str, fetcher: WebFetcher | None) -> Client:
    """Client ID Metadata Document: fetched with the SSRF-protected fetcher (public
    addresses only, size cap, no redirect to private networks), cached and bounded."""
    if not valid_client_id_url(url):
        raise OAuthError("invalid_client", "Invalid client_id URL", code=ec.OAU_INVALID_CLIENT)
    hit = _cimd_cache.get(url)
    if hit is not None and hit[0] > time.monotonic():
        return hit[1]
    if fetcher is None:
        raise OAuthError(
            "invalid_client", "Metadata documents unavailable", code=ec.OAU_INVALID_CLIENT
        )
    try:
        page = await fetcher.fetch(url)
    except FetchError as exc:
        raise OAuthError(
            "invalid_client", "Client metadata document unreachable", code=ec.OAU_INVALID_CLIENT
        ) from exc
    if page.status != 200 or len(page.text) > _CIMD_MAX_BYTES or page.final_url != url:
        raise OAuthError(
            "invalid_client", "Client metadata document unusable", code=ec.OAU_INVALID_CLIENT
        )
    try:
        meta = json.loads(page.text)
    except ValueError as exc:
        raise OAuthError(
            "invalid_client", "Client metadata is not JSON", code=ec.OAU_INVALID_CLIENT
        ) from exc
    if not isinstance(meta, dict) or meta.get("client_id") != url:
        raise OAuthError(
            "invalid_client", "client_id in the document does not match", code=ec.OAU_INVALID_CLIENT
        )
    name, uris = _validate_metadata(meta)
    client = Client(url, name, uris, True)
    await session.execute(
        insert(OAuthClient)
        .values(client_id=url, name=name, redirect_uris=list(uris))
        .on_conflict_do_update(
            index_elements=[OAuthClient.client_id],
            set_={"name": name, "redirect_uris": list(uris)},
        )
    )
    _cimd_cache[url] = (time.monotonic() + _CIMD_TTL, client)
    _cimd_cache.move_to_end(url)
    while len(_cimd_cache) > _CIMD_CACHE_SIZE:
        _cimd_cache.popitem(last=False)
    return client


@dataclass(frozen=True, slots=True)
class AuthorizeRequest:
    client: Client
    redirect_uri: str
    state: str | None
    code_challenge: str
    resource: str
    scope: str


def check_redirect(client: Client, redirect_uri: str | None) -> str:
    """Never redirect to an unregistered URI (errors are shown on gate's page)."""
    if redirect_uri is None and len(client.redirect_uris) == 1:
        return client.redirect_uris[0]
    if redirect_uri and any(redirect_uri_matches(r, redirect_uri) for r in client.redirect_uris):
        return redirect_uri
    raise OAuthError("invalid_request", "Redirect URI not registered", code=ec.OAU_BAD_REDIRECT)


def check_authorize(
    client: Client,
    redirect_uri: str,
    *,
    response_type: str | None,
    code_challenge: str | None,
    code_challenge_method: str | None,
    state: str | None,
    resource: str | None,
    scope: str | None,
    resources: frozenset[str],
    default_resource: str,
) -> AuthorizeRequest:
    if response_type != "code":
        raise OAuthError(
            "unsupported_response_type", "response_type must be code", code=ec.OAU_UNSUPPORTED
        )
    if not code_challenge or code_challenge_method != "S256":
        raise OAuthError("invalid_request", "PKCE with S256 is required", code=ec.OAU_UNSUPPORTED)
    if not 43 <= len(code_challenge) <= 128:
        raise _bad_request("Invalid code_challenge")
    target = (resource or default_resource).rstrip("/")
    if target not in resources:
        raise OAuthError("invalid_target", "Unknown resource", code=ec.OAU_INVALID_REQUEST)
    if state is not None and len(state) > 500:
        raise _bad_request("state too long")
    requested = set((scope or SCOPE).split())
    if not requested <= {SCOPE}:
        raise OAuthError("invalid_scope", "Unknown scope", code=ec.OAU_INVALID_REQUEST)
    return AuthorizeRequest(client, redirect_uri, state, code_challenge, target, SCOPE)


async def pending_authorization(
    session: AsyncSession, request: AuthorizeRequest, *, account_id: int, session_id: int
) -> str:
    """Store the request until the person approves it on the consent page."""
    return await create_challenge(
        session,
        ChallengePurpose.AUTHORIZE,
        ttl=AUTHORIZE_TTL,
        account_id=account_id,
        session_id=session_id,
        data={
            "client_id": request.client.client_id,
            "client_name": request.client.name,
            "redirect_uri": request.redirect_uri,
            "state": request.state,
            "code_challenge": request.code_challenge,
            "resource": request.resource,
            "scope": request.scope,
        },
    )


async def decide(
    session: AsyncSession, handle: str, *, session_id: int, approve: bool
) -> tuple[str, str | None, str | None]:
    """Consume the consent: returns (redirect_uri, state, authorization code or None)."""
    row = await take_challenge(session, handle, ChallengePurpose.AUTHORIZE)
    if row.session_id != session_id or row.account_id is None:
        raise InvalidInput("Consent belongs to another session", code=ec.AUTH_CHALLENGE_INVALID)
    data = row.data
    if not approve:
        return str(data["redirect_uri"]), data.get("state"), None
    code = await create_challenge(
        session,
        ChallengePurpose.AUTH_CODE,
        ttl=CODE_TTL,
        account_id=row.account_id,
        data={k: data[k] for k in ("client_id", "redirect_uri", "code_challenge", "resource")},
    )
    await publish(
        session,
        "oauth.authorized",
        {"account_id": str(row.account_id), "client_id": str(data["client_id"])},
        aggregate_type="account",
        aggregate_id=row.account_id,
        actor=f"account:{row.account_id}",
    )
    return str(data["redirect_uri"]), data.get("state"), code


@dataclass(frozen=True, slots=True)
class Tokens:
    access_token: str
    refresh_token: str
    expires_in: int
    scope: str


async def _issue(
    session: AsyncSession,
    *,
    account_id: int,
    client_id: str,
    audience: str,
    access_ttl: int,
    refresh_days: int,
    family: int | None,
) -> Tokens:
    moment = datetime.now(UTC)
    access = new_token(ACCESS_PREFIX)
    refresh = new_token(REFRESH_PREFIX)
    row = AuthSession(
        account_id=account_id,
        kind=SessionKind.OAUTH.value,
        token_hash=digest(access),
        refresh_hash=digest(refresh),
        parent_id=family,
        client_id=client_id,
        audience=audience,
        scope=SCOPE,
        created_at=moment,
        last_seen_at=moment,
        expires_at=moment + timedelta(seconds=access_ttl),
        refresh_expires_at=moment + timedelta(days=refresh_days),
    )
    session.add(row)
    await session.flush()
    return Tokens(access, refresh, access_ttl, SCOPE)


async def exchange_code(
    session: AsyncSession,
    *,
    client_id: str | None,
    code: str | None,
    redirect_uri: str | None,
    code_verifier: str | None,
    resource: str | None,
    access_ttl: int,
    refresh_days: int,
) -> Tokens | OAuthError:
    try:
        row = await take_challenge(session, code, ChallengePurpose.AUTH_CODE)
    except InvalidInput:
        raise OAuthError(
            "invalid_grant", "Code invalid, expired or used", code=ec.OAU_INVALID_GRANT
        ) from None
    # From here on the code is spent: a failed attempt is returned (not raised) so the
    # transaction commits and the code cannot be tried again.
    data = row.data
    if data["client_id"] != client_id or data["redirect_uri"] != redirect_uri:
        return OAuthError("invalid_grant", "Client or redirect mismatch", code=ec.OAU_INVALID_GRANT)
    if not code_verifier or not pkce_valid(code_verifier, str(data["code_challenge"])):
        return OAuthError("invalid_grant", "PKCE verification failed", code=ec.OAU_INVALID_GRANT)
    if resource is not None and resource.rstrip("/") != data["resource"]:
        return OAuthError("invalid_target", "Resource mismatch", code=ec.OAU_INVALID_GRANT)
    assert row.account_id is not None  # noqa: S101 (set by decide)
    return await _issue(
        session,
        account_id=row.account_id,
        client_id=str(data["client_id"]),
        audience=str(data["resource"]),
        access_ttl=access_ttl,
        refresh_days=refresh_days,
        family=None,
    )


async def refresh(
    session: AsyncSession,
    *,
    client_id: str | None,
    refresh_token: str | None,
    resource: str | None,
    access_ttl: int,
    refresh_days: int,
) -> Tokens | None:
    """Rotate a refresh token (OAuth 2.1, public clients). Reusing an already rotated
    token revokes the whole family (it was stolen or replayed) and returns None: the
    caller commits the revocation, then answers ``invalid_grant``."""
    if not refresh_token:
        raise OAuthError("invalid_request", "refresh_token is required", code=ec.OAU_INVALID_GRANT)
    row = await session.scalar(
        select(AuthSession)
        .where(
            AuthSession.refresh_hash == digest(refresh_token),
            AuthSession.kind == SessionKind.OAUTH.value,
        )
        .with_for_update()
    )
    moment = datetime.now(UTC)
    if row is None or row.client_id != client_id:
        raise OAuthError("invalid_grant", "Unknown refresh token", code=ec.OAU_INVALID_GRANT)
    family = row.parent_id or row.id
    if row.revoked_at is not None or (row.refresh_expires_at or moment) <= moment:
        await session.execute(
            update(AuthSession)
            .where(
                or_(AuthSession.id == family, AuthSession.parent_id == family),
                AuthSession.revoked_at.is_(None),
            )
            .values(revoked_at=moment)
        )
        return None
    if resource is not None and resource.rstrip("/") != row.audience:
        raise OAuthError("invalid_target", "Resource mismatch", code=ec.OAU_INVALID_GRANT)
    row.revoked_at = moment
    return await _issue(
        session,
        account_id=row.account_id,
        client_id=row.client_id or "",
        audience=row.audience or "",
        access_ttl=access_ttl,
        refresh_days=refresh_days,
        family=family,
    )


async def revoke(session: AsyncSession, token: str) -> None:
    """RFC 7009: always succeeds; revokes the access token or the refresh family."""
    hashed = digest(token)
    row = await session.scalar(
        select(AuthSession).where(
            AuthSession.kind == SessionKind.OAUTH.value,
            or_(AuthSession.token_hash == hashed, AuthSession.refresh_hash == hashed),
        )
    )
    if row is None:
        return
    family = row.parent_id or row.id
    await session.execute(
        update(AuthSession)
        .where(
            or_(AuthSession.id == family, AuthSession.parent_id == family),
            AuthSession.revoked_at.is_(None),
        )
        .values(revoked_at=datetime.now(UTC))
    )
