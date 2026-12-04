"""Gate routes of accounts, roles, personal permissions and the audit log."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable, Coroutine
from typing import Any

import httpx
import pytest

from tower.core.db.database import Database

from .conftest import TokenFactory, make_settings
from .websession import SITE, web_cookies

OWNER, EDITOR, OTHER = 111, 222, 333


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


async def test_roles_permissions_and_audit_flow(
    client: httpx.AsyncClient,
    make_token: TokenFactory,
    add_staff: Callable[..., Coroutine[Any, Any, None]],
    db: Database,
) -> None:
    token = await make_token("intercom")
    await add_staff(EDITOR, ["editor"])

    me = (await client.get("/v1/me", headers=h(token, OWNER))).json()
    assert me["is_owner"] and "roles:manage" in me["effective_permissions"]
    # Critical permissions are never usable through the bot, owners included...
    r = await client.post("/v1/roles", json={"name": "Bot"}, headers=h(token, OWNER))
    assert r.status_code == 403 and r.json()["error"]["code"] == "TWR-AUTH-006"
    # ...only on the website, in a secure session.
    owner: dict[str, Any] = {"cookies": await web_cookies(db, OWNER), "headers": {"Origin": SITE}}

    r = await client.post(
        "/v1/roles",
        json={"name": "Moderators", "permissions": ["users:restrict"]},
        **owner,
    )
    assert r.status_code == 201, r.text
    role_id = r.json()["id"]

    other = (await client.put(f"/v1/accounts/discord/{OTHER}", **owner)).json()
    r = await client.patch(f"/v1/accounts/{other['id']}/roles", json={"add": [role_id]}, **owner)
    assert [x["name"] for x in r.json()["roles"]] == ["Moderators"]
    r = await client.patch(
        f"/v1/accounts/{other['id']}/permissions",
        json={"changes": {"users:restrict": "deny"}},
        **owner,
    )
    assert r.json()["denied"] == ["users:restrict"]
    assert "users:restrict" not in r.json()["effective_permissions"]

    # The editor holds neither roles:manage nor audit:read: refused and logged.
    r = await client.post("/v1/roles", json={"name": "X"}, headers=h(token, EDITOR))
    assert r.status_code == 403
    log = (await client.get("/v1/audit?outcome=denied", **owner)).json()
    assert log["items"][0]["action"] == "POST /v1/roles"
    assert log["items"][0]["data"]["permission"] == "roles:manage"
    assert (await client.get("/v1/audit", headers=h(token, EDITOR))).status_code == 403
    actions = [e["action"] for e in (await client.get("/v1/audit", **owner)).json()["items"]]
    assert {"role.created", "account.roles_changed", "account.permissions_changed"} <= set(actions)
