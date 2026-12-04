from __future__ import annotations

import uuid
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest

from tower.core.db.database import Database

from .test_case_instruction import frame as frame_case
from .test_case_instruction import make_case
from .test_gate_factcheck import EDITOR, REVIEWER, AddStaff, bot, h

__all__ = ["bot"]

AUTHOR = 2001
OTHER = 2002
OBJECTION = {"kind": "method_objection", "body": "The base year is cherry-picked", "lang": "en"}
COMMENT = {"kind": "comment", "body": "Interesting", "lang": "en"}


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
    assert r.status_code == 201
    root = r.json()
    assert root["kind"] == "comment" and root["response"] is None and root["team"] is False
    first = await post(client, people, case, OTHER, {**COMMENT, "parent_id": root["id"]})
    second = await post(client, people, case, AUTHOR, {**COMMENT, "parent_id": first.json()["id"]})
    assert second.status_code == 201
    body = await thread(client, case)  # anonymous read of a published case
    assert [m["parent_id"] for m in body["messages"]] == [None, root["id"], root["id"]]
    assert body["summary"] == {"pending": 0, "handled": 0}


async def test_unpublished_thread_is_for_the_team_and_anonymous_cannot_post(
    client: httpx.AsyncClient, people: str, db: Database
) -> None:
    case = await make_case(db)
    assert (await client.get(f"/v1/cases/{case}/discussion")).status_code == 404
    r = await client.post(f"/v1/cases/{case}/discussion/messages", json=COMMENT)
    assert r.status_code in (401, 403)
    assert (await post(client, people, case, REVIEWER, COMMENT)).status_code == 201
    assert len((await thread(client, case, people, REVIEWER))["messages"]) == 1


async def test_objection_is_pending_until_the_team_responds(
    client: httpx.AsyncClient, people: str, db: Database
) -> None:
    case = await make_case(db, status="published")
    objection = (await post(client, people, case, AUTHOR, OBJECTION)).json()
    assert objection["response"] == "pending"
    assert (await thread(client, case))["summary"] == {"pending": 1, "handled": 0}
    url = f"/v1/discussion/messages/{objection['id']}/response"
    answer = {"decision": "rejected", "text": "The base year follows the INSEE series."}
    assert (await client.post(url, json=answer, headers=h(people, OTHER))).status_code == 403
    r = await client.post(url, json=answer, headers=h(people, REVIEWER))
    assert r.status_code == 200 and r.json()["response"] == "rejected"
    assert (await thread(client, case))["summary"] == {"pending": 0, "handled": 1}


async def test_hide_and_restore_by_a_moderator(
    client: httpx.AsyncClient, people: str, db: Database
) -> None:
    case = await make_case(db, status="published")
    message = (await post(client, people, case, AUTHOR, COMMENT)).json()
    url = f"/v1/discussion/messages/{message['id']}"
    assert (
        await client.post(f"{url}/hide", json={"reason": "Off topic"}, headers=h(people, REVIEWER))
    ).status_code == 403  # reviewers do not moderate
    r = await client.post(f"{url}/hide", json={"reason": "Off topic"}, headers=h(people, EDITOR))
    assert r.status_code == 200 and r.json()["status"] == "hidden"
    public = (await thread(client, case))["messages"][0]
    assert public["body"] is None and public["moderation_reason"] == "Off topic"
    moderator = (await thread(client, case, people, EDITOR))["messages"][0]
    assert moderator["body"] == COMMENT["body"]
    r = await client.post(f"{url}/restore", json={}, headers=h(people, EDITOR))
    assert r.status_code == 200 and r.json()["status"] == "visible"


async def test_closed_thread_accepts_only_correction_requests(
    client: httpx.AsyncClient, people: str, db: Database
) -> None:
    case = await make_case(db, status="published")
    until = (datetime.now(UTC) + timedelta(days=2)).isoformat()
    settings = {"closed": True, "closed_until": until, "reason": "Brigading"}
    url = f"/v1/cases/{case}/discussion/settings"
    assert (await client.put(url, json=settings, headers=h(people, AUTHOR))).status_code == 403
    r = await client.put(url, json=settings, headers=h(people, EDITOR))
    assert r.status_code == 200 and r.json()["closed"] is True
    r = await post(client, people, case, AUTHOR, COMMENT)
    assert r.status_code == 409 and r.json()["error"]["code"] == "TWR-DSC-003"
    r = await post(client, people, case, AUTHOR, {**OBJECTION, "kind": "correction_request"})
    assert r.status_code == 201
    view = await thread(client, case)
    assert view["closed"] is True and view["reason"] == "Brigading"


async def test_slow_mode_returns_429(client: httpx.AsyncClient, people: str, db: Database) -> None:
    case = await make_case(db, status="published")
    r = await client.put(
        f"/v1/cases/{case}/discussion/settings",
        json={"slow_mode_s": 600},
        headers=h(people, EDITOR),
    )
    assert r.status_code == 200 and r.json()["slow_mode_s"] == 600
    assert (await post(client, people, case, AUTHOR, COMMENT)).status_code == 201
    r = await post(client, people, case, AUTHOR, COMMENT)
    assert r.status_code == 429 and r.json()["error"]["code"] == "TWR-DSC-004"
    assert r.json()["error"]["details"]["retry_after_s"] > 0
    assert (await post(client, people, case, OTHER, COMMENT)).status_code == 201


async def test_report_list_and_uphold_hides_the_message(
    client: httpx.AsyncClient, people: str, db: Database
) -> None:
    case = await make_case(db, status="published")
    message = (await post(client, people, case, AUTHOR, COMMENT)).json()
    url = f"/v1/discussion/messages/{message['id']}/reports"
    body = {"reason": "spam", "note": "ads"}
    assert (await client.post(url, json=body, headers=h(people, AUTHOR))).status_code == 403
    r = await client.post(url, json=body, headers=h(people, OTHER))
    assert r.status_code == 201
    report_id = r.json()["id"]
    again = await client.post(url, json=body, headers=h(people, OTHER))
    assert again.status_code == 409 and again.json()["error"]["code"] == "TWR-DSC-009"
    assert (await client.get("/v1/discussion/reports", headers=h(people, OTHER))).status_code == 403
    listing = await client.get("/v1/discussion/reports", headers=h(people, EDITOR))
    assert [i["id"] for i in listing.json()["items"]] == [report_id]
    assert listing.json()["items"][0]["reports"] == 1
    r = await client.post(
        f"/v1/discussion/reports/{report_id}",
        json={"decision": "upheld"},
        headers=h(people, EDITOR),
    )
    assert r.status_code == 200 and r.json() == {"closed": 1}
    assert (await thread(client, case))["messages"][0]["status"] == "hidden"
    empty = await client.get("/v1/discussion/reports", headers=h(people, EDITOR))
    assert empty.json()["items"] == []


async def test_transfer_of_a_sourced_message_creates_evidence(
    client: httpx.AsyncClient, people: str, db: Database
) -> None:
    case = await make_case(db)
    await frame_case(db, case)
    refutes = {
        "kind": "refutes",
        "body": "The official series says otherwise",
        "lang": "en",
        "source_url": "https://insee.example/series",
    }
    message = (await post(client, people, case, REVIEWER, refutes)).json()
    url = f"/v1/discussion/messages/{message['id']}/transfer"
    r = await client.post(url, json={"source_rank": "primary"}, headers=h(people, REVIEWER))
    assert r.status_code == 201, r.text
    assert r.json()["evidence_id"] and r.json()["status"]
    again = await client.post(url, json={"source_rank": "primary"}, headers=h(people, REVIEWER))
    assert again.status_code == 409 and again.json()["error"]["code"] == "TWR-DSC-008"
    assert (await thread(client, case, people, REVIEWER))["messages"][0]["evidence_id"] == (
        r.json()["evidence_id"]
    )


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
