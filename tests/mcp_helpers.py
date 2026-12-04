"""MCP test helpers: a gate with ``/mcp`` mounted, OAuth access tokens for ``…/mcp``
(rows written directly, as after a real authorization) and JSON-RPC calls."""

from __future__ import annotations

from collections.abc import AsyncIterator, Mapping
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest

from tower.core.auth.secrets import ACCESS_PREFIX, digest, new_token
from tower.core.config import Settings
from tower.core.db.database import Database
from tower.core.models.login import AuthSession
from tower.core.usecases import accounts

from .conftest import make_settings

PUBLIC_URL = "https://api.test"
MCP_AUDIENCE = f"{PUBLIC_URL}/mcp"
VERSION = "2026-07-28"


def mcp_settings(**overrides: Any) -> Settings:
    return make_settings(mcp_enabled=True, public_url=PUBLIC_URL, **overrides)


@pytest.fixture
async def mcp_client(db: Database) -> AsyncIterator[httpx.AsyncClient]:
    from tower.gate.app import create_app

    app = create_app(mcp_settings())
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://gate") as c:
            yield c


async def mcp_token(db: Database, discord_id: int, *, audience: str = MCP_AUDIENCE) -> str:
    """Access token of the account linked to ``discord_id`` (created if needed)."""
    token = new_token(ACCESS_PREFIX)
    now = datetime.now(UTC)
    async with db.transaction() as s:
        account, _ = await accounts.provision_discord(s, discord_id, actor_label="test")
        s.add(
            AuthSession(
                account_id=account.id,
                kind="oauth",
                token_hash=digest(token),
                client_id="https://client.test/meta.json",
                audience=audience,
                scope="tower",
                created_at=now,
                last_seen_at=now,
                expires_at=now + timedelta(hours=1),
            )
        )
    return token


async def rpc(
    client: httpx.AsyncClient,
    token: str | None,
    method: str,
    params: Mapping[str, Any] | None = None,
    *,
    modern: bool = True,
    rpc_id: int = 1,
    headers: Mapping[str, str] | None = None,
) -> httpx.Response:
    body_params: dict[str, Any] = dict(params or {})
    sent: dict[str, str] = {"Accept": "application/json, text/event-stream"}
    if modern:
        body_params["_meta"] = {
            "io.modelcontextprotocol/protocolVersion": VERSION,
            "io.modelcontextprotocol/clientInfo": {"name": "pytest", "version": "1"},
            "io.modelcontextprotocol/clientCapabilities": {},
        }
        sent |= {"MCP-Protocol-Version": VERSION, "Mcp-Method": method}
        if method == "tools/call":
            sent["Mcp-Name"] = str(body_params["name"])
    if token:
        sent["Authorization"] = f"Bearer {token}"
    sent |= dict(headers or {})
    body = {"jsonrpc": "2.0", "id": rpc_id, "method": method, "params": body_params}
    return await client.post("/mcp", json=body, headers=sent)


async def call(
    client: httpx.AsyncClient, token: str, tool: str, arguments: Mapping[str, Any]
) -> dict[str, Any]:
    """``tools/call`` result (``structuredContent`` plus ``isError``)."""
    r = await rpc(client, token, "tools/call", {"name": tool, "arguments": dict(arguments)})
    assert r.status_code == 200, r.text
    result: dict[str, Any] = r.json()["result"]
    out: dict[str, Any] = dict(result["structuredContent"])
    out["_is_error"] = bool(result.get("isError"))
    return out
