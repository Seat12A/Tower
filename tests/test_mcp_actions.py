"""MCP generic API access: list_actions and call_action (in-process, as the person)."""

from __future__ import annotations

from typing import Any

import httpx
from sqlalchemy import select

from tower.core.db.database import Database
from tower.core.models.discussions import DiscussionMessage

from .mcp_helpers import call, mcp_client, mcp_token, rpc
from .test_case_instruction import make_case

__all__ = ["mcp_client"]

MEMBER = 7301
POST = "POST /v1/cases/{case_id}/discussion/messages"


def error_code(result: dict[str, Any]) -> str:
    assert result["_is_error"] is True, result
    code: str = result["error"]["code"]
    return code


async def test_list_actions_skips_flows_and_describes(
    mcp_client: httpx.AsyncClient, db: Database
) -> None:
    token = await mcp_token(db, MEMBER)
    tools = (await rpc(mcp_client, token, "tools/list")).json()["result"]["tools"]
    by_name = {t["name"]: t for t in tools}
    assert by_name["call_action"]["annotations"]["destructiveHint"] is True
    assert by_name["list_actions"]["annotations"]["readOnlyHint"] is True
    listed = await call(mcp_client, token, "list_actions", {})
    assert len(listed["actions"]) <= 40 and "cases" in listed["tags"]
    everything = await call(mcp_client, token, "list_actions", {"query": "/v1/"})
    assert everything["total"] > 50
    found = await call(mcp_client, token, "list_actions", {"query": "discussion messages"})
    assert POST in [a["action"] for a in found["actions"]]
    for flow in ("/v1/auth/", "/oauth", "/mcp", "/v1/ops", "/v1/events", "/v1/ingest"):
        hits = await call(mcp_client, token, "list_actions", {"query": flow})
        assert [a for a in hits["actions"] if flow in a["action"]] == []
    detail = await call(mcp_client, token, "list_actions", {"action": POST})
    assert detail["params"]["required"] == ["case_id"]
    assert {"body", "lang"} <= set(detail["body"]["properties"])
    assert detail["read_only"] is False


async def test_call_action_runs_as_the_person_and_flags_ai(
    mcp_client: httpx.AsyncClient, db: Database
) -> None:
    case = await make_case(db)
    token = await mcp_token(db, MEMBER)
    posted = await call(
        mcp_client,
        token,
        "call_action",
        {
            "action": POST,
            "params": {"case_id": str(case)},
            "body": {"body": "Context added", "lang": "en", "ai_assisted": False},
        },
    )
    assert posted["_is_error"] is False and posted["status"] == 201
    assert posted["result"]["source"] == "seat12a_api"
    async with db.session() as s:
        row = await s.scalar(select(DiscussionMessage))
        assert row is not None and row.ai_assisted is True
        assert row.author_account_id is not None
    read = await call(
        mcp_client,
        token,
        "call_action",
        {"action": "GET /v1/cases/{case_id}/discussion", "params": {"case_id": str(case)}},
    )
    assert read["status"] == 200 and "untrusted" in read["result"]
    # The relayed identity never outlives the call: a bare HTTP request stays anonymous.
    anonymous = await mcp_client.post(
        f"/v1/cases/{case}/discussion/messages", json={"body": "x", "lang": "en"}
    )
    assert anonymous.status_code in (401, 403)


async def test_call_action_errors(mcp_client: httpx.AsyncClient, db: Database) -> None:
    case = await make_case(db)
    token = await mcp_token(db, MEMBER)
    refused = await call(
        mcp_client,
        token,
        "call_action",
        {
            "action": "POST /v1/factcheck/requests",
            "body": {"platform": "x", "external_id": "1850000000000000042"},
        },
    )
    assert error_code(refused).startswith("TWR-AUTH-")
    unknown = await call(mcp_client, token, "call_action", {"action": "GET /v1/nothing"})
    assert error_code(unknown) == "TWR-MCP-008"
    hidden = await call(mcp_client, token, "call_action", {"action": "POST /v1/auth/logout"})
    assert error_code(hidden) == "TWR-MCP-008"
    missing = await call(mcp_client, token, "call_action", {"action": POST, "body": {}})
    assert error_code(missing) == "TWR-MCP-008"
    invalid = await call(
        mcp_client,
        token,
        "call_action",
        {"action": POST, "params": {"case_id": str(case)}, "body": {"lang": "en"}},
    )
    assert error_code(invalid) == "TWR-GEN-001"
    malformed = await call(mcp_client, token, "call_action", {"action": "rm -rf /"})
    assert error_code(malformed) == "TWR-MCP-003"
