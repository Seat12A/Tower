from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable, Coroutine
from typing import Any

import httpx
import orjson
import pytest
import uvicorn
from fastapi import FastAPI

from tower.core.config import Settings
from tower.core.db.database import Database
from tower.core.domain.security import Permission
from tower.core.errors import get_reporter
from tower.core.events.outbox import publish
from tower.core.models.errors import ErrorReport

from .conftest import TokenFactory

STAFF = 111111111111111111
POST = "1850000000000000001"


def h(token: str | None = None, staff: int | None = None) -> dict[str, str]:
    headers = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if staff:
        headers["X-Acting-Discord-Id"] = str(staff)
    return headers


async def test_health_and_ready(client: httpx.AsyncClient) -> None:
    assert (await client.get("/health")).json()["status"] == "ok"
    assert (await client.get("/ready")).json() == {"status": "ready"}


async def test_auth_errors(
    client: httpx.AsyncClient,
    make_token: TokenFactory,
    add_staff: Callable[..., Coroutine[Any, Any, None]],
) -> None:
    r = await client.get("/v1/cases", headers=h("t12a_nope"))
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "TWR-AUTH-001"
    assert r.json()["error"]["request_id"] == r.headers["x-request-id"]

    revoked = await make_token("old", revoked=True)
    assert (await client.get("/v1/cases", headers=h(revoked))).status_code == 401

    r = await client.get("/v1/cases", headers=h(None, STAFF))
    assert r.json()["error"]["code"] == "TWR-AUTH-002"

    token = await make_token()
    # An unknown Discord ID gets an account (base role) on first use.
    r = await client.get("/v1/cases", headers=h(token, STAFF))
    assert r.status_code == 200

    await add_staff(STAFF, ["reviewer"], active=False)
    assert (await client.get("/v1/cases", headers=h(token, STAFF))).status_code == 403


async def test_case_lifecycle(
    client: httpx.AsyncClient,
    make_token: TokenFactory,
    add_staff: Callable[..., Coroutine[Any, Any, None]],
) -> None:
    token = await make_token()
    await add_staff(STAFF, ["editor"])
    staff = h(token, STAFF)

    r = await client.post(
        "/v1/cases", json={"kind": "fact_check", "x_post_id": POST}, headers=staff
    )
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["status"] == "requested" and d["x_post_id"] == POST
    assert d["request_count"] == 1
    pid = d["public_id"]

    # The public does not see an unpublished case.
    assert (await client.get(f"/v1/cases/{pid}")).json()["error"]["code"] == "TWR-DOS-001"

    # Publishing goes through the verdict circuit, never a bare transition.
    r = await client.post(f"/v1/cases/{pid}/transitions", json={"to": "published"}, headers=staff)
    assert r.status_code == 409 and r.json()["error"]["code"] == "TWR-DOS-002"
    r = await client.post(f"/v1/cases/{pid}/transitions", json={"to": "reviewing"}, headers=staff)
    assert r.status_code == 409 and r.json()["error"]["code"] == "TWR-DOS-002"

    r = await client.post(
        f"/v1/cases/{pid}/transitions",
        json={"to": "investigating", "expected_version": 1},
        headers=staff,
    )
    assert r.json()["status"] == "investigating"
    assert r.json()["assigned_to"] == str(STAFF) and r.json()["investigator_id"] is not None
    r = await client.post(
        f"/v1/cases/{pid}/transitions",
        json={"to": "requested", "expected_version": 1},
        headers=staff,
    )
    assert r.status_code == 409 and r.json()["error"]["code"] == "TWR-GEN-003"
    # Handing a case back needs a reason.
    r = await client.post(f"/v1/cases/{pid}/transitions", json={"to": "requested"}, headers=staff)
    assert r.status_code == 422 and r.json()["error"]["code"] == "TWR-DOS-022"

    # The X link is recorded only once the verdict is published.
    url = "https://x.com/seat12a/status/1850000000000000999"
    r = await client.post(f"/v1/cases/{pid}/publish", json={"url": "https://bad"}, headers=staff)
    assert r.json()["error"]["code"] == "TWR-DOS-003"
    r = await client.post(f"/v1/cases/{pid}/publish", json={"url": url}, headers=staff)
    assert r.status_code == 409 and r.json()["error"]["code"] == "TWR-DOS-002"

    r = await client.post(
        f"/v1/cases/{pid}/transitions",
        json={"to": "closed", "reason": "Opinion, nothing to verify"},
        headers=staff,
    )
    assert r.json()["status"] == "closed"
    # A legacy target name is still understood (rejected -> closed is a no-op edge here).
    r = await client.post(
        f"/v1/cases/{pid}/transitions",
        json={"to": "received", "reason": "Reopened: new evidence"},
        headers=staff,
    )
    assert r.json()["status"] == "requested" and r.json()["investigator_id"] is None

    history = (await client.get(f"/v1/cases/{pid}/history", headers=staff)).json()
    assert [e["to_status"] for e in history] == [
        "requested",
        "investigating",
        "closed",
        "requested",
    ]
    assert {e["actor"] for e in history} == {"account:1@intercom"}


async def test_reviewer_cannot_close_an_investigated_case(
    client: httpx.AsyncClient,
    make_token: TokenFactory,
    add_staff: Callable[..., Coroutine[Any, Any, None]],
) -> None:
    token = await make_token()
    await add_staff(STAFF, ["reviewer"])
    staff = h(token, STAFF)
    pid = (await client.post("/v1/cases", json={"kind": "fact_check"}, headers=staff)).json()[
        "public_id"
    ]
    await client.post(f"/v1/cases/{pid}/transitions", json={"to": "investigating"}, headers=staff)
    r = await client.post(
        f"/v1/cases/{pid}/transitions",
        json={"to": "closed", "reason": "Not worth it"},
        headers=staff,
    )
    assert r.status_code == 403 and r.json()["error"]["code"] == "TWR-AUTH-005"


async def test_queue_orders_by_public_score(
    client: httpx.AsyncClient,
    make_token: TokenFactory,
    add_staff: Callable[..., Coroutine[Any, Any, None]],
) -> None:
    token = await make_token()
    await add_staff(STAFF, ["editor"])
    staff = h(token, STAFF)
    first = (
        await client.post("/v1/cases", json={"kind": "fact_check", "x_post_id": "1"}, headers=staff)
    ).json()
    second = (
        await client.post("/v1/cases", json={"kind": "fact_check", "x_post_id": "2"}, headers=staff)
    ).json()
    # Same post requested again by the same person: no second case, no second request.
    again = (
        await client.post("/v1/cases", json={"kind": "fact_check", "x_post_id": "2"}, headers=staff)
    ).json()
    assert again["public_id"] == second["public_id"] and again["request_count"] == 1

    r = await client.post(
        f"/v1/cases/{second['short_id']}/queue", json={"risk": "health"}, headers=staff
    )
    assert r.status_code == 422  # a reason is required
    r = await client.post(
        f"/v1/cases/{second['short_id']}/queue",
        json={"risk": "health", "reason": "Vaccine safety claim"},
        headers=staff,
    )
    assert r.status_code == 200 and r.json()["score"]["risk"] == 25.0
    queue = (await client.get("/v1/cases/queue", headers=staff)).json()
    assert [e["case"]["public_id"] for e in queue] == [second["public_id"], first["public_id"]]
    assert queue[0]["score"]["total"] > queue[1]["score"]["total"]
    assert (await client.get("/v1/cases/queue")).status_code == 403


async def test_moderation_kind_is_rejected(
    client: httpx.AsyncClient,
    make_token: TokenFactory,
    add_staff: Callable[..., Coroutine[Any, Any, None]],
) -> None:
    token = await make_token()
    await add_staff(STAFF, ["reviewer"])
    r = await client.post("/v1/cases", json={"kind": "moderation"}, headers=h(token, STAFF))
    assert r.status_code == 422 and r.json()["error"]["code"] == "TWR-GEN-001"


async def test_validation_error_format(client: httpx.AsyncClient, make_token: TokenFactory) -> None:
    token = await make_token()
    r = await client.post("/v1/cases", json={"kind": "nope", "x_post_id": 12}, headers=h(token))
    assert r.status_code == 422
    err = r.json()["error"]
    assert err["code"] == "TWR-GEN-001"
    assert {e["field"] for e in err["details"]["errors"]} == {"body.kind", "body.x_post_id"}
    r = await client.get("/v1/nonexistent")
    assert r.status_code == 404 and r.json()["error"]["code"] == "TWR-GEN-002"


async def test_unexpected_error_is_stored(client: httpx.AsyncClient, db: Database) -> None:
    app: FastAPI = client._transport.app  # type: ignore[attr-defined]

    @app.get("/boom")
    async def boom() -> None:
        raise RuntimeError("unexpected outage")

    r = await client.get("/boom")
    assert r.status_code == 500
    err = r.json()["error"]
    assert err["code"] == "TWR-INT-001" and err["message"] == "Internal error"
    assert "outage" not in r.text  # no leak of the detail
    await get_reporter().flush()
    async with db.session() as s:
        report = await s.get(ErrorReport, err["fingerprint"])
    assert report is not None and report.last_context["request_id"] == err["request_id"]


async def test_errors_api(
    client: httpx.AsyncClient, make_token: TokenFactory, db: Database
) -> None:
    from tower.core.domain import error_codes as ec

    fp = get_reporter().capture(ec.MNT_TASK_FAILED, RuntimeError("x"))
    await get_reporter().flush()
    admin = await make_token("admin-tool")
    limited = await make_token("site", scopes=[Permission.CASE_READ])
    assert (await client.get("/v1/errors", headers=h(limited))).status_code == 403
    rows = (await client.get("/v1/errors", headers=h(admin))).json()
    assert [r["fingerprint"] for r in rows] == [fp]
    detail = (await client.get(f"/v1/errors/{fp}", headers=h(admin))).json()
    assert "RuntimeError" in detail["last_traceback"]
    assert detail["hint"] == ec.MNT_TASK_FAILED.hint
    assert detail["retryable"] is ec.MNT_TASK_FAILED.retryable
    r = await client.post(f"/v1/errors/{fp}/resolve", json={"note": "ok"}, headers=h(admin))
    assert r.json()["resolved_by"] == "service:admin-tool"
    assert (await client.get("/v1/errors", headers=h(admin))).json() == []
    catalog = (await client.get("/v1/errors/catalog")).json()
    assert any(c["code"] == "TWR-DOS-002" for c in catalog)


async def _read_sse(response: httpx.Response, count: int) -> list[dict[str, str]]:
    events: list[dict[str, str]] = []
    current: dict[str, str] = {}
    async with asyncio.timeout(5):
        async for line in response.aiter_lines():
            if not line:
                if "data" in current:
                    events.append(current)
                    if len(events) == count:
                        return events
                current = {}
                continue
            if line.startswith(":"):
                continue
            key, _, value = line.partition(": ")
            current[key] = value
    return events


@pytest.fixture
async def live_url(settings: Settings, db: Database) -> AsyncIterator[str]:
    """Real uvicorn server: ASGITransport cannot stream an endless response."""
    from tower.gate.app import create_app

    config = uvicorn.Config(
        create_app(settings), host="127.0.0.1", port=0, log_config=None, lifespan="on"
    )
    server = uvicorn.Server(config)
    task = asyncio.create_task(server.serve())
    while not server.started:
        await asyncio.sleep(0.02)
    port = server.servers[0].sockets[0].getsockname()[1]
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    await task


async def test_sse_stream_and_resume(live_url: str, make_token: TokenFactory, db: Database) -> None:
    token = await make_token()
    async with httpx.AsyncClient(base_url=live_url, timeout=5) as client:
        anon = await client.get("/v1/events", params={"after": "0"})
        assert anon.status_code == 403

        async with db.transaction() as s:
            await publish(s, "test.one", {"n": 1})
            await publish(s, "test.two", {"n": 2})

        async with client.stream("GET", "/v1/events", params={"after": "0"}, headers=h(token)) as r:
            assert r.headers["content-type"].startswith("text/event-stream")
            first = await _read_sse(r, 1)
        assert first[0]["event"] == "test.one"

        async def later() -> None:
            await asyncio.sleep(0.3)
            async with db.transaction() as s:
                await publish(s, "test.three", {"n": 3})

        task = asyncio.create_task(later())
        resume = {**h(token), "Last-Event-ID": first[0]["id"]}
        async with client.stream("GET", "/v1/events", headers=resume) as r:
            rest = await _read_sse(r, 2)
        await task
    assert [e["event"] for e in rest] == ["test.two", "test.three"]
    assert orjson.loads(rest[1]["data"])["payload"] == {"n": 3}


def test_bind_socket_accepts_ipv4_and_ipv6() -> None:
    import socket

    from tower.gate.server import bind_socket

    assert bind_socket("127.0.0.1", 0) is None
    sock = bind_socket("::", 0)
    assert sock is not None
    try:
        sock.listen()
        port = sock.getsockname()[1]
        targets = [(socket.AF_INET, "127.0.0.1")]
        if sock.family == socket.AF_INET6:  # dual stack; IPv4 fallback otherwise
            assert sock.getsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY) == 0
            targets.append((socket.AF_INET6, "::1"))
        for family, addr in targets:
            with socket.socket(family, socket.SOCK_STREAM) as client:
                client.settimeout(2)
                client.connect((addr, port))
    finally:
        sock.close()
