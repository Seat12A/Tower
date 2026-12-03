"""Resolve an actor from the information in a request.

Small short-lived in-memory cache (``TOWER_AUTH_CACHE_TTL``) to avoid one SQL query
per call; a revocation takes effect at the latest after this delay.
"""

from __future__ import annotations

import time
from collections.abc import Iterable
from typing import Any

from sqlalchemy import select

from tower.core.auth.tokens import hash_token
from tower.core.db.database import Database
from tower.core.domain import error_codes as ec
from tower.core.domain.errors import PermissionDenied, Unauthenticated
from tower.core.domain.security import (
    PUBLIC_PERMISSIONS,
    Actor,
    Permission,
    RoleKind,
    to_permission,
)
from tower.core.models.auth import Role, ServiceClient
from tower.core.models.badges import Badge, BadgeOrgKey
from tower.core.usecases import accounts
from tower.core.usecases.accounts import AccountView

_MAX_ENTRIES = 1024


class _TTLCache:
    def __init__(self, ttl: float) -> None:
        self.ttl = ttl
        self._data: dict[Any, tuple[float, Any]] = {}

    def get(self, key: Any) -> Any:
        hit = self._data.get(key)
        if hit is None or hit[0] < time.monotonic():
            return None
        return hit[1]

    def drop(self, key: Any) -> None:
        self._data.pop(key, None)

    def clear(self) -> None:
        self._data.clear()

    def put(self, key: Any, value: Any) -> None:
        if len(self._data) >= _MAX_ENTRIES:
            self._data.clear()
        self._data[key] = (time.monotonic() + self.ttl, value)


class ActorResolver:
    def __init__(
        self, db: Database, *, cache_ttl: float = 15.0, admin_ids: Iterable[int] = ()
    ) -> None:
        self.db = db
        self.admin_ids = frozenset(admin_ids)
        self._services = _TTLCache(cache_ttl)
        self._account_cache = _TTLCache(cache_ttl)
        self._visitors_cache = _TTLCache(cache_ttl)
        self._orgs = _TTLCache(cache_ttl)

    async def resolve(self, token: str | None, acting_discord_id: str | None) -> Actor:
        if not token:
            if acting_discord_id:
                raise Unauthenticated(
                    "X-Acting-Discord-Id requires a service token",
                    code=ec.AUTH_ACTING_WITHOUT_TOKEN,
                )
            return Actor.anonymous(await self._visitors())
        service = await self._service(token)
        if acting_discord_id is None:
            return service
        try:
            discord_id = int(acting_discord_id)
        except ValueError:
            raise Unauthenticated(
                "Invalid X-Acting-Discord-Id", code=ec.AUTH_BAD_ACTING_ID
            ) from None
        view = await self._account(discord_id, service)
        if view.status == "banned":
            raise PermissionDenied("Account is banned", code=ec.ACC_BANNED, account_id=str(view.id))
        effective = frozenset(q for p in view.effective if (q := to_permission(p)) is not None)
        return Actor.account(
            view.id,
            effective,
            service,
            discord_id=discord_id,
            is_owner=view.is_owner,
            rank=view.rank,
        )

    async def resolve_organization(self, token: str) -> Actor:
        """Organisation key (``X-Organization-Token``): valid while the key is not revoked
        and the organisation badge is active. Never combined with another credential."""
        digest = hash_token(token)
        cached = self._orgs.get(digest)
        if cached is not None:
            return cached  # type: ignore[no-any-return]
        async with self.db.session() as session:
            public_id = await session.scalar(
                select(Badge.public_id)
                .join(BadgeOrgKey, BadgeOrgKey.org_badge_id == Badge.id)
                .where(
                    BadgeOrgKey.token_hash == digest,
                    BadgeOrgKey.revoked_at.is_(None),
                    Badge.status == "active",
                )
            )
        if public_id is None:
            raise Unauthenticated(
                "Organisation token is invalid or revoked", code=ec.BDG_ORG_TOKEN_INVALID
            )
        actor = Actor.organization(str(public_id))
        self._orgs.put(digest, actor)
        return actor

    def forget_all(self) -> None:
        """Drop cached accounts and the Visitors role (after a role or permission change
        on this replica; other replicas catch up within the TTL)."""
        self._account_cache.clear()
        self._visitors_cache.clear()

    async def _service(self, token: str) -> Actor:
        digest = hash_token(token)
        cached = self._services.get(digest)
        if cached is not None:
            return cached  # type: ignore[no-any-return]
        async with self.db.session() as session:
            client = await session.scalar(
                select(ServiceClient).where(
                    ServiceClient.token_hash == digest, ServiceClient.revoked_at.is_(None)
                )
            )
        if client is None:
            raise Unauthenticated("Service token is invalid or revoked", code=ec.AUTH_INVALID_TOKEN)
        scopes = frozenset(q for s in client.scopes if (q := to_permission(s)) is not None)
        actor = Actor.service(client.name, scopes)
        self._services.put(digest, actor)
        return actor

    async def _account(self, discord_id: int, service: Actor) -> AccountView:
        """The account linked to a Discord ID (created on first use)."""
        cached = self._account_cache.get(discord_id)
        if cached is not None:
            return cached  # type: ignore[no-any-return]
        async with self.db.transaction() as session:
            account, _ = await accounts.provision_discord(
                session, discord_id, actor_label=service.label
            )
            view = await accounts.account_view(session, account, self.admin_ids)
        self._account_cache.put(discord_id, view)
        return view

    async def _visitors(self) -> frozenset[Permission]:
        cached = self._visitors_cache.get("visitors")
        if cached is not None:
            return cached  # type: ignore[no-any-return]
        async with self.db.session() as session:
            stored = await session.scalar(
                select(Role.permissions).where(Role.kind == RoleKind.VISITORS.value)
            )
        found = (
            PUBLIC_PERMISSIONS
            if stored is None
            else frozenset(q for p in stored if (q := to_permission(p)) is not None)
        )
        self._visitors_cache.put("visitors", found)
        return found
