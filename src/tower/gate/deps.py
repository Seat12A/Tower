from __future__ import annotations

from collections.abc import AsyncIterator
from contextvars import ContextVar
from typing import Annotated

from fastapi import Depends, Header, Request
from sqlalchemy.ext.asyncio import AsyncSession

from tower.core.auth.secrets import ACCESS_PREFIX
from tower.core.db.database import Database
from tower.core.domain import error_codes as ec
from tower.core.domain.errors import Unauthenticated
from tower.core.domain.security import Actor
from tower.gate.cookies import SAFE_METHODS, SECURE_COOKIE, WEB_COOKIE, check_origin

BRIDGED_ACTOR: ContextVar[Actor | None] = ContextVar("tower_bridged_actor", default=None)
"""Actor of an in-process API call made by the MCP bridge (``call_action``), already
authenticated by ``/mcp`` with its OAuth limits (critical permissions dormant). Only
code running in this process can set it; an HTTP request never can."""


def get_db(request: Request) -> Database:
    db: Database = request.app.state.db
    return db


async def read_session(db: Annotated[Database, Depends(get_db)]) -> AsyncIterator[AsyncSession]:
    async with db.session() as session:
        yield session


async def write_session(db: Annotated[Database, Depends(get_db)]) -> AsyncIterator[AsyncSession]:
    async with db.transaction() as session:
        yield session


async def _log_secure_read(request: Request, actor: Actor) -> None:
    """Every action in a secure session is logged, reads included (docs/auth.md)."""
    from tower.core.events import audit

    db: Database = request.app.state.db
    async with db.transaction() as session:
        await audit.record(
            session,
            "secure.read",
            actor=actor.label,
            target_type="path",
            target_id=request.url.path[:200],
            data={"session_id": str(actor.session_id)},
        )


async def current_actor(
    request: Request,
    authorization: Annotated[str | None, Header()] = None,
    x_acting_discord_id: Annotated[str | None, Header()] = None,
    x_organization_token: Annotated[str | None, Header()] = None,
) -> Actor:
    bridged = BRIDGED_ACTOR.get()
    if bridged is not None:
        request.state.actor = bridged
        return bridged
    if x_organization_token is not None:
        if authorization or x_acting_discord_id:
            raise Unauthenticated(
                "X-Organization-Token cannot be combined with another credential",
                code=ec.BDG_ORG_TOKEN_MIXED,
            )
        org: Actor = await request.app.state.resolver.resolve_organization(
            x_organization_token.strip()
        )
        return org
    token = None
    if authorization:
        scheme, _, value = authorization.partition(" ")
        if scheme.lower() == "bearer" and value:
            token = value.strip()
    resolver = request.app.state.resolver
    web_cookie = request.cookies.get(WEB_COOKIE)
    actor: Actor
    if token and token.startswith(ACCESS_PREFIX):
        if x_acting_discord_id:
            raise Unauthenticated(
                "X-Acting-Discord-Id requires a service token",
                code=ec.AUTH_ACTING_WITHOUT_TOKEN,
            )
        actor = await resolver.resolve_access_token(token)
    elif token is None and web_cookie and not x_acting_discord_id:
        check_origin(
            request.method,
            request.headers.get("origin"),
            request.headers.get("referer"),
            request.app.state.settings,
        )
        actor = await resolver.resolve_web(web_cookie, request.cookies.get(SECURE_COOKIE))
        if actor.secure and request.method in SAFE_METHODS:
            await _log_secure_read(request, actor)
    else:
        actor = await resolver.resolve(token, x_acting_discord_id)
    request.state.actor = actor  # for the audit entry of a denied attempt
    return actor


ActorDep = Annotated[Actor, Depends(current_actor)]
ReadSession = Annotated[AsyncSession, Depends(read_session)]
WriteSession = Annotated[AsyncSession, Depends(write_session)]
DbDep = Annotated[Database, Depends(get_db)]
