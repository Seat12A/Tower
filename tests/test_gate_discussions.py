from __future__ import annotations

import uuid
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest

from tower.core.db.database import Database

from .test_case_instruction import make_case
from .test_gate_factcheck import EDITOR, REVIEWER, AddStaff, bot, h

__all__ = ["bot"]

AUTHOR = 2001
OTHER = 2002
COMMENT = {"body": "**Interesting**", "lang": "en"}


async def post(
    client: httpx.AsyncClient, token: str, case: uuid.UUID, who: int, body: Mapping[str, object]
) -> httpx.Response:
    return await client.post(
        f"/v1/cases/{case}/discussion/messages", json=body, headers=h(token, who)
    )


@pytest.fixture
async def people(bot: str, add_staff: AddStaff) -> str:
    await add_staff(AUTHOR, [])
    await add_staff(OTHER, [])
    return bot


async def thread(
    client: httpx.AsyncClient, case: uuid.UUID, token: str | None = None, who: int | None = None
) -> dict[str, Any]:
    headers = h(token, who) if token else {}
    r = await client.get(f"/v1/cases/{case}/discussion", headers=headers)
    assert r.status_code == 200, r.text
    body: dict[str, Any] = r.json()
    return body


async def test_post_read_and_reply_attaches_to_the_root(
    client: httpx.AsyncClient, people: str, db: Database
) -> None:
    case = await make_case(db, status="published")
    r = await post(client, people, case, AUTHOR, COMMENT)
    assert r.status_code == 201, r.text
    root = r.json()
    first = await post(client, people, case, OTHER, {**COMMENT, "parent_id": root["id"]})
    second = await post(client, people, case, AUTHOR, {**COMMENT, "parent_id": first.json()["id"]})
    assert second.status_code == 201 and second.json()["parent_id"] is not None
    body = await thread(client, case)  # anonymous read of a published case
    assert [m["parent_id"] for m in body["messages"]] == [None, root["id"], root["id"]]
    assert body["messages"][0]["body"] == "**Interesting**" and body["closed"] is False
    typed = await post(client, people, case, AUTHOR, {**COMMENT, "kind": "question"})
    assert typed.status_code == 422  # no more typed messages


async def test_unpublished_thread_is_for_the_team_and_anonymous_cannot_post(
    client: httpx.AsyncClient, people: str, db: Database
) -> None:
    case = await make_case(db)
    assert (await client.get(f"/v1/cases/{case}/discussion")).status_code == 404
    r = await client.post(f"/v1/cases/{case}/discussion/messages", json=COMMENT)
    assert r.status_code in (401, 403)
    assert (await post(client, people, case, REVIEWER, COMMENT)).status_code == 201
    assert len((await thread(client, case, people, REVIEWER))["messages"]) == 1


async def test_reactions(client: httpx.AsyncClient, people: str, db: Database) -> None:
    case = await make_case(db, status="published")
    mid = (await post(client, people, case, AUTHOR, COMMENT)).json()["id"]
    url = f"/v1/discussion/messages/{mid}/reactions"
    r = await client.put(f"{url}/%F0%9F%91%8D", headers=h(people, OTHER))
    assert r.status_code == 200 and r.json() == [{"emoji": "\U0001f44d", "count": 1, "mine": True}]
    await client.put(f"{url}/%F0%9F%91%8D", headers=h(people, OTHER))  # idempotent
    await client.put(f"{url}/%F0%9F%91%8D", headers=h(people, AUTHOR))
    await client.put(f"{url}/:eyes:", headers=h(people, AUTHOR))
    body = await thread(client, case, people, OTHER)
    assert body["messages"][0]["reactions"] == [
        {"emoji": "\U0001f44d", "count": 2, "mine": True},
        {"emoji": ":eyes:", "count": 1, "mine": False},
    ]
    bad = await client.put(f"{url}/hello", headers=h(people, AUTHOR))
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "TWR-DSC-013"
    assert (await client.put(f"{url}/:eyes:")).status_code in (401, 403)
    r = await client.delete(f"{url}/%F0%9F%91%8D", headers=h(people, OTHER))
    assert r.status_code == 200 and r.json()[0] == {
        "emoji": "\U0001f44d",
        "count": 1,
        "mine": False,
    }


async def test_hide_and_restore_by_a_moderator(
    client: httpx.AsyncClient, people: str, db: Database
) -> None:
    case = await make_case(db, status="published")
    mid = (await post(client, people, case, AUTHOR, COMMENT)).json()["id"]
    url = f"/v1/discussion/messages/{mid}"
    denied = await client.post(f"{url}/hide", json={"reason": "x"}, headers=h(people, OTHER))
    assert denied.status_code == 403
    r = await client.post(f"{url}/hide", json={"reason": "Attack"}, headers=h(people, EDITOR))
    assert r.status_code == 200 and r.json()["status"] == "hidden"
    seen = (await thread(client, case, people, OTHER))["messages"][0]
    assert seen["body"] is None and seen["moderation_reason"] == "Attack"
    assert (await thread(client, case, people, EDITOR))["messages"][0]["body"] == "**Interesting**"
    r = await client.post(f"{url}/restore", headers=h(people, EDITOR))
    assert r.status_code == 200 and r.json()["status"] == "visible"


async def test_closed_discussion(client: httpx.AsyncClient, people: str, db: Database) -> None:
    case = await make_case(db, status="published")
    url = f"/v1/cases/{case}/discussion/closure"
    denied = await client.put(url, json={"closed": True}, headers=h(people, OTHER))
    assert denied.status_code == 403
    r = await client.put(url, json={"closed": True, "reason": "Flooded"}, headers=h(people, EDITOR))
    assert r.status_code == 200 and r.json() == {"closed": True, "until": None, "reason": "Flooded"}
    refused = await post(client, people, case, AUTHOR, COMMENT)
    assert refused.status_code == 409 and refused.json()["error"]["code"] == "TWR-DSC-003"
    assert (await post(client, people, case, EDITOR, COMMENT)).status_code == 201
    assert (await thread(client, case))["closed"] is True
    late = (datetime.now(UTC) + timedelta(days=400)).isoformat()
    bad = await client.put(url, json={"closed": True, "until": late}, headers=h(people, EDITOR))
    assert bad.status_code == 422
    r = await client.put(url, json={"closed": False}, headers=h(people, EDITOR))
    assert r.json()["closed"] is False
    assert (await post(client, people, case, AUTHOR, COMMENT)).status_code == 201


async def test_restricted_account_can_read_but_not_post(
    client: httpx.AsyncClient, people: str, db: Database
) -> None:
    case = await make_case(db, status="published")
    me = await client.get("/v1/me", headers=h(people, AUTHOR))
    account_id = me.json()["id"]
    until = (datetime.now(UTC) + timedelta(days=3)).isoformat()
    r = await client.post(
        f"/v1/accounts/{account_id}/status",
        json={"status": "restricted", "reason": "Insults", "until": until},
        headers=h(people, EDITOR),
    )
    assert r.status_code == 200, r.text
    assert r.json()["restricted_until"] is not None
    assert (await post(client, people, case, AUTHOR, COMMENT)).status_code == 403
    assert len((await thread(client, case, people, AUTHOR))["messages"]) == 0
    r = await client.post(
        f"/v1/accounts/{account_id}/status",
        json={"status": "active", "reason": "Over", "until": until},
        headers=h(people, EDITOR),
    )
    assert r.status_code == 422  # an end date only applies to a restriction
