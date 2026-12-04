"""MCP transport: authentication, origin, dual-era protocol, headers, tool calls."""

from __future__ import annotations

from typing import Any

import httpx
import pytest

from tower.core.db.database import Database
from tower.core.domain import error_codes as ec
from tower.core.domain.errors import NotFound
from tower.core.domain.security import Permission
from tower.gate.mcp import tools as registry
from tower.gate.mcp.tools import Tool, ToolContext, schema

from .mcp_helpers import PUBLIC_URL, call, mcp_client, mcp_token, rpc

__all__ = ["mcp_client"]

PERSON = 7101


async def _echo(ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    if args["text"] == "missing":
        raise NotFound("nothing here", code=ec.MCP_POST_NOT_FOUND)
    if args["text"] == "boom":
        raise RuntimeError("unexpected")
    return {"echo": args["text"], "account": str(ctx.actor.account_id)}


ECHO = Tool(
    name="test_echo",
    title="Echo",
    description="Test tool",
    input_schema=schema({"text": {"type": "string", "maxLength": 10}}, ["text"]),
    handler=_echo,
)
ADMIN_ONLY = Tool(
    name="test_admin",
    title="Admin",
    description="Needs a permission",
    input_schema=schema({}),
    handler=_echo,
    permission=Permission.CASE_PUBLISH,
)


@pytest.fixture
def echo_tools(monkeypatch: pytest.MonkeyPatch) -> None:
    registry.load_tools()
    monkeypatch.setitem(registry.REGISTRY, ECHO.name, ECHO)
    monkeypatch.setitem(registry.REGISTRY, ADMIN_ONLY.name, ADMIN_ONLY)


async def test_requires_an_mcp_token(mcp_client: httpx.AsyncClient, db: Database) -> None:
    r = await rpc(mcp_client, None, "tools/list")
    assert r.status_code == 401
    challenge = r.headers["www-authenticate"]
    assert f'resource_metadata="{PUBLIC_URL}/.well-known/oauth-protected-resource/mcp"' in challenge
    rest_token = await mcp_token(db, PERSON, audience=PUBLIC_URL)  # REST audience only
    assert (await rpc(mcp_client, rest_token, "tools/list")).status_code == 401


async def test_origin_and_methods(mcp_client: httpx.AsyncClient, db: Database) -> None:
    token = await mcp_token(db, PERSON)
    bad = await rpc(mcp_client, token, "ping", headers={"Origin": "https://evil.test"})
    assert bad.status_code == 403
    assert (await mcp_client.get("/mcp")).status_code == 405
    assert (await mcp_client.delete("/mcp")).status_code == 405
    note = await mcp_client.post(
        "/mcp",
        json={"jsonrpc": "2.0", "method": "notifications/initialized"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert note.status_code == 202 and note.content == b""


async def test_modern_discover_and_version_checks(
    mcp_client: httpx.AsyncClient, db: Database
) -> None:
    token = await mcp_token(db, PERSON)
    r = await rpc(mcp_client, token, "server/discover")
    result = r.json()["result"]
    assert result["resultType"] == "complete"
    assert (
        "2026-07-28" in result["supportedVersions"] and "2025-11-25" in result["supportedVersions"]
    )
    assert result["capabilities"] == {"tools": {}} and "Seat 12A" in result["instructions"]
    assert result["_meta"]["io.modelcontextprotocol/serverInfo"]["name"] == "seat12a-tower"
    mismatch = await rpc(mcp_client, token, "ping", headers={"Mcp-Method": "tools/list"})
    assert mismatch.status_code == 400 and mismatch.json()["error"]["code"] == -32020
    body = {
        "jsonrpc": "2.0",
        "id": 3,
        "method": "ping",
        "params": {"_meta": {"io.modelcontextprotocol/protocolVersion": "1900-01-01"}},
    }
    old = await mcp_client.post(
        "/mcp",
        json=body,
        headers={"Authorization": f"Bearer {token}", "MCP-Protocol-Version": "1900-01-01"},
    )
    assert old.status_code == 400
    error = old.json()["error"]
    assert error["code"] == -32022 and error["data"]["requested"] == "1900-01-01"
    unknown = await rpc(mcp_client, token, "resources/list")
    assert unknown.status_code == 404 and unknown.json()["error"]["code"] == -32601


async def test_legacy_initialize_is_stateless(mcp_client: httpx.AsyncClient, db: Database) -> None:
    token = await mcp_token(db, PERSON)
    r = await rpc(mcp_client, token, "initialize", {"protocolVersion": "2025-11-25"}, modern=False)
    assert r.status_code == 200 and "mcp-session-id" not in r.headers
    result = r.json()["result"]
    assert result["protocolVersion"] == "2025-11-25" and "tools" in result["capabilities"]
    newer = await rpc(
        mcp_client, token, "initialize", {"protocolVersion": "2099-01-01"}, modern=False
    )
    assert newer.json()["result"]["protocolVersion"] == "2025-11-25"
    listed = await rpc(
        mcp_client,
        token,
        "tools/list",
        modern=False,
        headers={"MCP-Protocol-Version": "2025-06-18"},
    )
    assert listed.status_code == 200 and "resultType" not in listed.json()["result"]


async def test_tools_follow_permissions_and_errors(
    mcp_client: httpx.AsyncClient, db: Database, echo_tools: None
) -> None:
    token = await mcp_token(db, PERSON)
    listed = (await rpc(mcp_client, token, "tools/list")).json()["result"]
    names = {t["name"] for t in listed["tools"]}
    assert "test_echo" in names and "test_admin" not in names
    assert listed["cacheScope"] == "private"
    hidden = await rpc(mcp_client, token, "tools/call", {"name": "test_admin", "arguments": {}})
    assert hidden.json()["error"]["code"] == -32602
    ok = await call(mcp_client, token, "test_echo", {"text": "hi"})
    assert ok["echo"] == "hi" and not ok["_is_error"]
    too_long = await call(mcp_client, token, "test_echo", {"text": "x" * 11})
    assert too_long["_is_error"] and too_long["error"]["code"] == ec.MCP_UNKNOWN_TOOL.code
    extra = await call(mcp_client, token, "test_echo", {"text": "a", "other": 1})
    assert extra["error"]["code"] == ec.MCP_UNKNOWN_TOOL.code
    missing = await call(mcp_client, token, "test_echo", {"text": "missing"})
    assert missing["error"]["code"] == ec.MCP_POST_NOT_FOUND.code
    boom = await call(mcp_client, token, "test_echo", {"text": "boom"})
    assert (
        boom["error"]["code"] == ec.MCP_TOOL_FAILED.code and "error_id" in boom["error"]["details"]
    )
    header = await rpc(
        mcp_client,
        token,
        "tools/call",
        {"name": "test_echo", "arguments": {"text": "hi"}},
        headers={"Mcp-Name": "=?base64?dGVzdF9lY2hv?="},  # base64 of "test_echo"
    )
    assert header.status_code == 200


async def test_calls_spend_the_mcp_quota(
    mcp_client: httpx.AsyncClient, db: Database, echo_tools: None
) -> None:
    from sqlalchemy import update

    from tower.core.models.auth import Role

    token = await mcp_token(db, PERSON + 1)
    async with db.transaction() as s:  # base role: 1 call a day (factor 0.25 → 1)
        await s.execute(update(Role).where(Role.kind == "base").values(quotas={"mcp.calls": 1}))
    try:
        assert not (await call(mcp_client, token, "test_echo", {"text": "a"}))["_is_error"]
        second = await call(mcp_client, token, "test_echo", {"text": "b"})
        assert second["_is_error"] and second["error"]["code"] == ec.QTA_EXCEEDED.code
    finally:
        async with db.transaction() as s:
            await s.execute(update(Role).where(Role.kind == "base").values(quotas={}))
