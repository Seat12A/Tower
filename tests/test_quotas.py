"""Daily per-account quotas: domain maths, atomic counter, role overrides, gate routes."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable, Coroutine
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from sqlalchemy import select, text

from tower.core.db.database import Database
from tower.core.domain import error_codes as ec
from tower.core.domain.errors import InvalidInput, PermissionDenied, QuotaExceeded
from tower.core.domain.quotas import (
    DEFAULT_LIMITS,
    INTERNAL_QUOTAS,
    Quota,
    effective_limit,
    tier_factor,
    validate_limits,
)
from tower.core.domain.security import Actor, Permission
from tower.core.models.auth import AccountRole, Role
from tower.core.usecases import accounts as accounts_uc
from tower.core.usecases import quotas as uc

from .conftest import TokenFactory, make_settings
from .websession import SITE, web_cookies

OWNER, MEMBER = 111, 222
NOW = datetime(2026, 12, 3, 12, 0, tzinfo=UTC)


# --- Domain -----------------------------------------------------------------------
def test_tier_factor() -> None:
    assert tier_factor(1, strong_link=False) == 0.25
    assert tier_factor(10, strong_link=False) == 0.5
    assert tier_factor(60, strong_link=False) == 1.0
    assert tier_factor(1, strong_link=True) == 0.5
    assert tier_factor(1, strong_link=True, accepted_contributions=5) == 1.0
    assert tier_factor(10, strong_link=True, accepted_contributions=9) == 1.0
    assert tier_factor(1, strong_link=False, accepted_contributions=4) == 0.25


def test_effective_limit() -> None:
    assert effective_limit([None, None], 10, 1.0) == 10
    assert effective_limit([5, 20, None], 10, 0.5) == 10
    assert effective_limit([], 3, 0.25) == 1  # never rounded down to nothing
    assert effective_limit([0], 10, 1.0) == 0  # 0 disables
    assert effective_limit([0, 4], 10, 1.0) == 4


def test_validate_limits() -> None:
    assert validate_limits({"cases.create": 0, "mcp.calls": 1000}) == {
        "cases.create": 0,
        "mcp.calls": 1000,
    }
    for bad in ({"nope": 1}, {"cases.create": -1}, {"cases.create": "3"}, {"cases.create": True}):
        with pytest.raises(InvalidInput) as err:
            validate_limits(bad)
        assert err.value.error_code is ec.QTA_UNKNOWN
    with pytest.raises(InvalidInput):
        validate_limits({"cases.create": 1_000_001})


def test_catalog_has_a_default_for_every_quota() -> None:
    assert set(DEFAULT_LIMITS) == set(Quota)


# --- Usecases ---------------------------------------------------------------------
async def _account(db: Database, discord_id: int = MEMBER, *, age_days: int = 60) -> int:
    async with db.transaction() as session:
        account, _ = await accounts_uc.provision_discord(session, discord_id, actor_label="test")
        await session.execute(
            text("UPDATE accounts SET created_at = :c WHERE id = :i"),
            {"c": NOW - timedelta(days=age_days), "i": account.id},
        )
        return account.id


def _actor(account_id: int) -> Actor:
    return Actor.account(account_id, frozenset())


async def test_consume_until_exceeded(db: Database) -> None:
    actor = _actor(await _account(db))
    limit = DEFAULT_LIMITS[Quota.FACTCHECK_AI_REQUEST]
    async with db.transaction() as session:
        for i in range(limit):
            left = await uc.consume(session, actor, Quota.FACTCHECK_AI_REQUEST, now=NOW)
            assert left == limit - i - 1
    async with db.transaction() as session:
        with pytest.raises(QuotaExceeded) as err:
            await uc.consume(session, actor, Quota.FACTCHECK_AI_REQUEST, now=NOW)
    assert err.value.error_code is ec.QTA_EXCEEDED
    assert err.value.http_status == 429
    assert err.value.details["limit"] == limit
    assert err.value.details["resets_at"] == "2026-12-04T00:00:00+00:00"


async def test_amount_larger_than_limit_is_refused_on_first_insert(db: Database) -> None:
    actor = _actor(await _account(db))
    async with db.transaction() as session:
        with pytest.raises(QuotaExceeded):
            await uc.consume(session, actor, Quota.FACTCHECK_AI_REQUEST, 99, now=NOW)


async def test_day_rollover_resets(db: Database) -> None:
    actor = _actor(await _account(db))
    limit = DEFAULT_LIMITS[Quota.FACTCHECK_AI_REQUEST]
    async with db.transaction() as session:
        await uc.consume(session, actor, Quota.FACTCHECK_AI_REQUEST, limit, now=NOW)
    async with db.transaction() as session:
        left = await uc.consume(
            session, actor, Quota.FACTCHECK_AI_REQUEST, now=NOW + timedelta(days=1)
        )
    assert left == limit - 1


async def test_owner_system_and_anonymous_are_unlimited(db: Database) -> None:
    async with db.transaction() as session:
        for actor in (
            Actor.system("t"),
            Actor.anonymous(),
            Actor.account(1, frozenset(), is_owner=True),
        ):
            assert await uc.consume(session, actor, Quota.CASES_CREATE, 10_000, now=NOW) == -1


async def test_young_account_gets_a_fraction(db: Database) -> None:
    # 1 day old but linked to Discord: tier 0 + strong link = 0.5 -> 3 * 0.5 = 1
    actor = _actor(await _account(db, age_days=1))
    async with db.transaction() as session:
        assert await uc.consume(session, actor, Quota.FACTCHECK_AI_REQUEST, now=NOW) == 0
        with pytest.raises(QuotaExceeded):
            await uc.consume(session, actor, Quota.FACTCHECK_AI_REQUEST, now=NOW)


async def test_role_quotas_override_default(db: Database) -> None:
    account_id = await _account(db)
    async with db.transaction() as session:
        role = Role(name="Heavy", kind="custom", position=1, permissions=[], public=False)
        role.quotas = {"factcheck.ai_request": 8, "cases.create": 0}
        session.add(role)
        await session.flush()
        session.add(AccountRole(account_id=account_id, role_id=role.id))
    actor = _actor(account_id)
    async with db.transaction() as session:
        assert await uc.consume(session, actor, Quota.FACTCHECK_AI_REQUEST, now=NOW) == 7
        with pytest.raises(QuotaExceeded):  # 0 = disabled
            await uc.consume(session, actor, Quota.CASES_CREATE, now=NOW)
        rows = {u.quota: u for u in await uc.usage(session, actor, now=NOW)}
    assert rows["factcheck.ai_request"].limit == 8 and rows["factcheck.ai_request"].used == 1
    assert rows["factcheck.ai_request"].remaining == 7
    assert rows["mcp.calls"].limit == DEFAULT_LIMITS[Quota.MCP_CALLS]


async def test_concurrent_consumes_cannot_exceed_limit(db: Database) -> None:
    subject = "ip:test"

    async def one() -> bool:
        try:
            async with db.transaction() as session:
                await uc.consume_subject(session, subject, Quota.SIGNUPS_IP, 3, now=NOW)
            return True
        except QuotaExceeded:
            return False

    results = await asyncio.gather(*(one() for _ in range(8)))
    assert sum(results) == 3
    async with db.transaction() as session:
        used = await session.scalar(
            text("SELECT used FROM quota_counters WHERE subject = :s"), {"s": subject}
        )
    assert used == 3


async def test_purge_counters(db: Database) -> None:
    async with db.transaction() as session:
        await uc.consume_subject(session, "ip:a", Quota.SIGNUPS_IP, 5, now=NOW - timedelta(days=30))
        await uc.consume_subject(session, "ip:b", Quota.SIGNUPS_IP, 5, now=NOW)
        assert await uc.purge_counters(session, now=NOW) == 1


async def test_set_role_quotas_requires_permission_and_validates(db: Database) -> None:
    async with db.transaction() as session:
        role = Role(name="Tuned", kind="custom", position=1, permissions=[], public=False)
        session.add(role)
        await session.flush()
        role_id = role.id
    async with db.transaction() as session:
        with pytest.raises(PermissionDenied):
            await uc.set_role_quotas(session, _actor(1), role_id, {"mcp.calls": 5})
    perms = frozenset({Permission.QUOTAS_MANAGE})
    dormant = Actor.account(1, perms, rank=5)  # critical permission, no secure session
    async with db.transaction() as session:
        with pytest.raises(PermissionDenied) as err:
            await uc.set_role_quotas(session, dormant, role_id, {"mcp.calls": 5})
    assert err.value.error_code is ec.AUTH_SECURE_SESSION_REQUIRED
    manager = Actor.account(1, perms, rank=5, channel="web", secure_factor="totp")
    async with db.transaction() as session:
        with pytest.raises(InvalidInput):
            await uc.set_role_quotas(session, manager, role_id, {"bogus": 5})
        assert await uc.set_role_quotas(session, manager, role_id, {"mcp.calls": 5}) == {
            "mcp.calls": 5
        }
    async with db.transaction() as session:
        stored = await session.scalar(select(Role.quotas).where(Role.id == role_id))
        topic = await session.scalar(
            text("SELECT topic FROM events WHERE topic = 'role.quotas_updated'")
        )
    assert stored == {"mcp.calls": 5}
    assert topic == "role.quotas_updated"
    low = Actor.account(1, perms, rank=0, channel="web", secure_factor="totp")
    async with db.transaction() as session:
        with pytest.raises(PermissionDenied):  # hierarchy: rank 0 vs position 1
            await uc.set_role_quotas(session, low, role_id, {"mcp.calls": 1})


# --- Gate -------------------------------------------------------------------------
def h(token: str, acting: int | None = None) -> dict[str, str]:
    out = {"Authorization": f"Bearer {token}"}
    if acting is not None:
        out["X-Acting-Discord-Id"] = str(acting)
    return out


@pytest.fixture
async def client(db: Database) -> AsyncIterator[httpx.AsyncClient]:
    from tower.gate.app import create_app

    app = create_app(make_settings(admin_discord_ids=[OWNER], cors_origins=SITE))
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://gate") as c:
            yield c


async def test_gate_my_quotas_and_catalog(
    client: httpx.AsyncClient,
    make_token: TokenFactory,
    add_staff: Callable[..., Coroutine[Any, Any, None]],
) -> None:
    token = await make_token("intercom")
    await add_staff(MEMBER, [])
    r = await client.get("/v1/me/quotas", headers=h(token, MEMBER))
    assert r.status_code == 200, r.text
    items = {i["quota"]: i for i in r.json()["items"]}
    assert set(items) == {q.value for q in Quota if q not in INTERNAL_QUOTAS}
    assert items["mcp.calls"]["used"] == 0 and items["mcp.calls"]["limit"] >= 1

    assert (await client.get("/v1/me/quotas", headers=h(token))).status_code in (401, 403)

    cat = await client.get("/v1/quotas", headers=h(token, OWNER))
    assert cat.status_code == 200
    assert {i["quota"] for i in cat.json()["items"]} == {
        q.value for q in Quota if q not in INTERNAL_QUOTAS
    }


async def test_gate_put_role_quotas(
    client: httpx.AsyncClient,
    make_token: TokenFactory,
    add_staff: Callable[..., Coroutine[Any, Any, None]],
    db: Database,
) -> None:
    token = await make_token("intercom")
    await add_staff(MEMBER, [])
    async with db.transaction() as session:
        role = Role(name="Quota role", kind="custom", position=1, permissions=[], public=False)
        session.add(role)
        await session.flush()
        role_id = role.id
    body = {"limits": {"mcp.calls": 7}}
    denied = await client.put(f"/v1/roles/{role_id}/quotas", json=body, headers=h(token, MEMBER))
    assert denied.status_code == 403
    via_bot = await client.put(f"/v1/roles/{role_id}/quotas", json=body, headers=h(token, OWNER))
    assert via_bot.json()["error"]["code"] == "TWR-AUTH-006"  # critical: never via the bot
    owner: dict[str, Any] = {"cookies": await web_cookies(db, OWNER), "headers": {"Origin": SITE}}
    ok = await client.put(f"/v1/roles/{role_id}/quotas", json=body, **owner)
    assert ok.status_code == 200, ok.text
    assert ok.json() == {"role_id": str(role_id), "limits": {"mcp.calls": 7}}
    bad = await client.put(f"/v1/roles/{role_id}/quotas", json={"limits": {"x": 1}}, **owner)
    assert bad.status_code == 422
    assert bad.json()["error"]["code"] == "TWR-QTA-002"
