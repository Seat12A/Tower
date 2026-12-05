"""Sign-in, second factors, secure sessions, OAuth server and their security properties
(redesign session 3; docs/auth.md). Mandatory security tests: stolen token without a
second factor, replay, restored browser session, escalation via manage_self, use
through an OAuth client (MCP), SSRF and open redirects."""

from __future__ import annotations

import base64
import os
import time
from collections.abc import AsyncIterator, Callable, Coroutine
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from sqlalchemy import select, update

from tests.conftest import TEST_ACCOUNT_IDS
from tower.core.db.database import Database
from tower.core.domain.auth import (
    SecurePolicy,
    SessionEnd,
    pkce_challenge,
    safe_return_to,
    secure_session_end,
    totp_code,
    totp_match,
    valid_client_id_url,
    valid_redirect_uri,
)
from tower.core.domain.security import Actor, Permission
from tower.core.models.auth import Account
from tower.core.models.login import AuthSession, WebAuthnCredential
from tower.core.ports.identity import AuthorizationRequest, ExternalIdentity

from .conftest import TokenFactory, make_settings
from .soft_webauthn import SoftKey
from .websession import SITE, account_for, web_cookies

OWNER, ALICE, BOB = 111, 222, 333
GATE = "https://gate.test"
KEY = base64.b64encode(os.urandom(32)).decode()


def _settings(**extra: Any) -> Any:
    return make_settings(
        admin_discord_ids=[OWNER],
        cors_origins=SITE,
        web_url=SITE,
        public_url=GATE,
        webauthn_rp_id="site.test",
        auth_encryption_key=KEY,
        **extra,
    )


@pytest.fixture
async def app(db: Database) -> AsyncIterator[Any]:
    from tower.gate.app import create_app

    application = create_app(_settings())
    async with application.router.lifespan_context(application):
        yield application


@asynccontextmanager
async def browser(
    app: Any, cookies: dict[str, str] | None = None
) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url=GATE, headers={"Origin": SITE}) as c:
        for name, value in (cookies or {}).items():
            c.cookies.set(name, value, domain="gate.test")
        yield c


def code(r: httpx.Response) -> str:
    return str(r.json()["error"]["code"])


# --- Domain ----------------------------------------------------------------------------


def test_secure_session_lifetimes() -> None:
    p = SecurePolicy(presence=120, idle=900, max_age=3600)
    t0 = datetime(2026, 1, 1, tzinfo=UTC)
    kw: dict[str, Any] = {"created_at": t0, "revoked_at": None, "policy": p}
    assert (
        secure_session_end(t0 + timedelta(seconds=60), last_seen_at=t0, last_presence_at=t0, **kw)
        is None
    )
    # Browser restored the cookie after the window was closed: no presence signal.
    assert (
        secure_session_end(t0 + timedelta(seconds=200), last_seen_at=t0, last_presence_at=t0, **kw)
        is SessionEnd.NO_PRESENCE
    )
    late = t0 + timedelta(seconds=1000)
    assert secure_session_end(late, last_seen_at=t0, last_presence_at=late, **kw) is SessionEnd.IDLE
    end = t0 + timedelta(seconds=3700)
    assert (
        secure_session_end(end, last_seen_at=end, last_presence_at=end, **kw) is SessionEnd.MAX_AGE
    )


def test_totp_rejects_replay_and_bad_codes() -> None:
    secret = os.urandom(20)
    now = time.time()
    good = totp_code(secret, int(now // 30))
    step = totp_match(secret, good, now, last_step=0)
    assert step == int(now // 30)
    assert totp_match(secret, good, now, last_step=step) == 0  # same code twice
    assert totp_match(secret, "12345", now, last_step=0) == 0
    assert totp_match(secret, "abcdef", now, last_step=0) == 0


def test_url_checks_block_open_redirects_and_ssrf_shapes() -> None:
    allowed = frozenset({SITE})
    assert safe_return_to(f"{SITE}/x", allowed, "/") == f"{SITE}/x"
    for bad in ("https://evil.test/", "//evil.test", "javascript:alert(1)", f"{SITE}\\@evil.test"):
        assert safe_return_to(bad, allowed, "/") == "/"
    assert valid_redirect_uri("https://app.test/cb")
    assert valid_redirect_uri("http://127.0.0.1:5000/cb")
    assert valid_redirect_uri("com.example.app:/cb")
    for bad in ("http://app.test/cb", "https://app.test/cb#x", "javascript:x", "data:x"):
        assert not valid_redirect_uri(bad)
    assert valid_client_id_url("https://client.test/meta.json")
    for bad in ("http://client.test/m", "https://client.test/", "https://u:p@client.test/m"):
        assert not valid_client_id_url(bad)


def test_critical_permissions_dormant_outside_a_web_secure_session() -> None:
    perms = frozenset({Permission.ROLES_MANAGE, Permission.CASE_REVIEW})
    plain = Actor.account(1, perms, channel="web")
    assert Permission.ROLES_MANAGE in plain.dormant and not plain.can(Permission.ROLES_MANAGE)
    secure = Actor.account(1, perms, channel="web", secure_factor="webauthn")
    assert secure.can(Permission.ROLES_MANAGE)
    oauth = Actor.account(1, perms, channel="oauth", secure_factor="webauthn", client_id="oauth:x")
    assert not oauth.can(Permission.ROLES_MANAGE)  # never through an OAuth client (MCP)
    owner_bot = Actor.account(1, frozenset(), Actor.service("intercom", perms), is_owner=True)
    assert not owner_bot.can(Permission.ROLES_MANAGE)  # owners too, through the bot


# --- Stolen tokens, restored sessions, CSRF -------------------------------------------


async def test_stolen_web_token_without_second_factor_cannot_use_critical(
    app: Any, db: Database
) -> None:
    async with browser(app, await web_cookies(db, OWNER, secure=False)) as c:
        r = await c.post("/v1/roles", json={"name": "Nope"})
        assert r.status_code == 403 and code(r) == "TWR-AUTH-006"
        me = (await c.get("/v1/auth/session")).json()
        assert not me["secure"] and "roles:manage" in me["critical_dormant"]


async def test_secure_cookie_only_works_with_its_own_web_session(app: Any, db: Database) -> None:
    owner = await web_cookies(db, OWNER)
    other = await web_cookies(db, OWNER, secure=False)
    stolen = {"t12a_session": other["t12a_session"], "t12a_secure": owner["t12a_secure"]}
    async with browser(app, stolen) as c:
        assert (await c.post("/v1/roles", json={"name": "Nope"})).status_code == 403
    async with browser(app, {"t12a_secure": owner["t12a_secure"]}) as c:  # alone: anonymous
        assert (await c.get("/v1/auth/session")).status_code == 401


async def test_restored_browser_session_dies_without_presence(app: Any, db: Database) -> None:
    cookies = await web_cookies(db, OWNER)
    async with browser(app, cookies) as c:
        assert (await c.get("/v1/auth/session")).json()["secure"]
        assert (await c.post("/v1/auth/secure/presence")).status_code == 200
        async with db.transaction() as s:  # window closed 5 minutes ago
            await s.execute(
                update(AuthSession)
                .where(AuthSession.kind == "secure")
                .values(last_presence_at=datetime.now(UTC) - timedelta(minutes=5))
            )
        assert not (await c.get("/v1/auth/session")).json()["secure"]
        async with db.session() as s:
            row = await s.scalar(select(AuthSession).where(AuthSession.kind == "secure"))
            assert row is not None and row.revoked_at is not None  # revoked on sight


async def test_cookie_writes_need_a_trusted_origin(app: Any, db: Database) -> None:
    cookies = await web_cookies(db, OWNER)
    async with browser(app, cookies) as c:
        r = await c.post("/v1/roles", json={"name": "X"}, headers={"Origin": "https://evil.test"})
        assert r.status_code == 403 and code(r) == "TWR-AUTH-016"
        assert (await c.post("/v1/roles", json={"name": "X"})).status_code == 201


async def test_logout_revokes_the_session(app: Any, db: Database) -> None:
    cookies = await web_cookies(db, ALICE, secure=False)
    async with browser(app, cookies) as c:
        assert (await c.post("/v1/auth/logout")).status_code == 204
    async with browser(app, cookies) as c:
        r = await c.get("/v1/auth/session")
        assert r.status_code == 401 and code(r) == "TWR-AUTH-007"


# --- Second factors and secure session ------------------------------------------------------


async def _register_key(c: httpx.AsyncClient, key: SoftKey, passkey: bool = False) -> str:
    r = await c.post("/v1/auth/webauthn/options", json={"passkey": passkey})
    assert r.status_code == 200, r.text
    body = r.json()
    r = await c.post(
        "/v1/auth/webauthn",
        json={"handle": body["handle"], "credential": key.register(body["options"])},
    )
    assert r.status_code == 201, r.text
    return str(r.json()["id"])


async def _open_secure(c: httpx.AsyncClient, key: SoftKey) -> httpx.Response:
    opts = (await c.post("/v1/auth/secure/options")).json()
    return await c.post(
        "/v1/auth/secure",
        json={"handle": opts["handle"], "credential": key.sign(opts["webauthn"]["challenge"])},
    )


async def test_key_registration_secure_session_and_replay(app: Any, db: Database) -> None:
    key = SoftKey("site.test", SITE)
    async with browser(app, await web_cookies(db, OWNER, secure=False)) as c:
        await _register_key(c, key)
        # A second key now needs a secure session (a stolen session cannot add one).
        r = await c.post("/v1/auth/webauthn/options", json={})
        assert r.status_code == 403 and code(r) == "TWR-AUTH-006"
        opts = (await c.post("/v1/auth/secure/options")).json()
        signed = key.sign(opts["webauthn"]["challenge"])
        r = await c.post("/v1/auth/secure", json={"handle": opts["handle"], "credential": signed})
        assert r.status_code == 200, r.text
        assert (
            "t12a_secure" in r.headers["set-cookie"]
            and "samesite=strict" in r.headers["set-cookie"].lower()
        )
        assert (await c.get("/v1/auth/session")).json()["secure_factor"] == "webauthn"
        # Replay of the same challenge and signature.
        r = await c.post("/v1/auth/secure", json={"handle": opts["handle"], "credential": signed})
        assert code(r) == "TWR-AUTH-010"
        assert (await c.post("/v1/roles", json={"name": "Mods"})).status_code == 201
        assert (await _register_key(c, SoftKey("site.test", SITE))) != ""


async def test_wrong_origin_signature_is_rejected_and_counted(app: Any, db: Database) -> None:
    key = SoftKey("site.test", SITE)
    async with browser(app, await web_cookies(db, ALICE, secure=False)) as c:
        await _register_key(c, key)
        opts = (await c.post("/v1/auth/secure/options")).json()
        phished = key.sign(opts["webauthn"]["challenge"], origin="https://evil.test")
        r = await c.post("/v1/auth/secure", json={"handle": opts["handle"], "credential": phished})
        assert r.status_code == 401 and code(r) == "TWR-AUTH-011"
    async with db.session() as s:
        from tower.core.models.login import QuotaCounter

        used = await s.scalar(
            select(QuotaCounter.used).where(QuotaCounter.quota == "auth.factor_failures")
        )
        assert used == 1


async def test_totp_and_recovery_codes(app: Any, db: Database) -> None:
    async with browser(app, await web_cookies(db, ALICE, secure=False)) as c:
        enrol = (await c.post("/v1/auth/totp")).json()
        secret = base64.b32decode(enrol["secret"] + "=" * (-len(enrol["secret"]) % 8))
        now = time.time()
        r = await c.post(
            "/v1/auth/totp/confirm", json={"code": totp_code(secret, int(now // 30) - 1)}
        )
        assert r.status_code == 200, r.text
        recovery = r.json()["recovery_codes"]
        assert len(recovery) == 10
        # The confirmation code (step -1) is spent; the current one opens a session.
        r = await c.post("/v1/auth/secure", json={"totp_code": totp_code(secret, int(now // 30))})
        assert r.status_code == 200 and r.json()["factor"] == "totp"
        r = await c.post("/v1/auth/secure", json={"totp_code": totp_code(secret, int(now // 30))})
        assert code(r) == "TWR-AUTH-011"  # replayed code
        assert (
            await c.post("/v1/auth/secure", json={"recovery_code": recovery[0]})
        ).status_code == 200
        r = await c.post("/v1/auth/secure", json={"recovery_code": recovery[0]})
        assert code(r) == "TWR-AUTH-011"  # single use


async def test_factor_failures_are_limited(app: Any, db: Database) -> None:
    from tower.gate.app import create_app

    strict = create_app(_settings(auth_factor_failures_per_day=3))
    cookies = await web_cookies(db, ALICE, secure=False)
    async with strict.router.lifespan_context(strict), browser(strict, cookies) as c:
        enrol = (await c.post("/v1/auth/totp")).json()
        secret = base64.b32decode(enrol["secret"] + "=" * (-len(enrol["secret"]) % 8))
        ok = totp_code(secret, int(time.time() // 30))
        assert (await c.post("/v1/auth/totp/confirm", json={"code": ok})).status_code == 200
        for _ in range(3):
            assert code(await c.post("/v1/auth/secure", json={"totp_code": "000000"})) in {
                "TWR-AUTH-011"
            }
        r = await c.post("/v1/auth/secure", json={"totp_code": "000000"})
        assert r.status_code == 429 and code(r) == "TWR-AUTH-012"


async def test_ops_needs_key_opened_secure_session(app: Any, db: Database) -> None:
    async with browser(app, await web_cookies(db, OWNER, factor="totp")) as c:
        r = await c.post("/v1/ops/commands", json={"kind": "sql", "body": "select 1"})
        assert r.status_code == 403 and code(r) == "TWR-AUTH-006"


# --- Escalation ------------------------------------------------------------------------------


async def test_manage_self_cannot_escalate(app: Any, db: Database) -> None:
    """Even in a secure session, permissions:manage_self only toggles what one holds."""
    alice = await account_for(db, ALICE)
    async with db.transaction() as s:
        from tower.core.models.auth import AccountPermission

        for p in ("permissions:manage_self", "roles:manage"):
            s.add(AccountPermission(account_id=alice, permission=p, state="allow"))
    async with browser(app, await web_cookies(db, ALICE)) as c:
        r = await c.patch(
            f"/v1/accounts/{alice}/permissions", json={"changes": {"ops:execute": "allow"}}
        )
        assert r.status_code == 403, r.text
        r = await c.patch(
            f"/v1/accounts/{alice}/permissions", json={"changes": {"cases:decide": "allow"}}
        )
        assert r.status_code == 403


# --- Ban with per-action key confirmation ---------------------------------------------------


async def test_ban_needs_a_key_confirmation_bound_to_the_target(app: Any, db: Database) -> None:
    key = SoftKey("site.test", SITE)
    bob = await account_for(db, BOB)
    alice = await account_for(db, ALICE)
    bob_cookies = await web_cookies(db, BOB, secure=False)
    async with browser(app, await web_cookies(db, OWNER, secure=False)) as c:
        await _register_key(c, key)
        assert (await _open_secure(c, key)).status_code == 200
        body = {"status": "banned", "reason": "spam"}
        r = await c.post(f"/v1/accounts/{bob}/status", json=body)
        assert r.status_code == 403 and code(r) == "TWR-AUTH-021"
        conf = (
            await c.post(
                "/v1/auth/confirmations", json={"action": "users:ban", "target": str(alice)}
            )
        ).json()
        signed = key.sign(conf["options"]["challenge"])
        r = await c.post(
            f"/v1/accounts/{bob}/status",
            json={**body, "confirmation": {"handle": conf["handle"], "credential": signed}},
        )
        assert r.status_code == 403 and code(r) == "TWR-AUTH-021"  # bound to another target
        conf = (
            await c.post("/v1/auth/confirmations", json={"action": "users:ban", "target": str(bob)})
        ).json()
        signed = key.sign(conf["options"]["challenge"])
        r = await c.post(
            f"/v1/accounts/{bob}/status",
            json={**body, "confirmation": {"handle": conf["handle"], "credential": signed}},
        )
        assert r.status_code == 200, r.text
        assert r.json()["status"] == "banned"
    async with browser(app, bob_cookies) as c:  # every session of the banned account ends
        assert (await c.get("/v1/auth/session")).status_code == 401


# --- External sign-in ------------------------------------------------------------------------


class FakeProvider:
    name = "github"
    form_post = False

    def __init__(self, subject: str = "4242") -> None:
        self.subject = subject
        self.seen: list[AuthorizationRequest] = []

    def authorize_url(self, request: AuthorizationRequest) -> str:
        self.seen.append(request)
        return f"https://idp.test/auth?state={request.state}"

    async def exchange(self, code: str, request: AuthorizationRequest) -> ExternalIdentity:
        assert code == "good" and request.code_verifier
        return ExternalIdentity("github", self.subject, "octo")


async def test_provider_sign_in_sign_up_link_and_limits(app: Any, db: Database) -> None:
    provider = FakeProvider()
    app.state.identity_providers = {"github": provider}
    async with browser(app) as c:
        r = await c.get("/v1/auth/login/github", params={"return_to": "https://evil.test/x"})
        assert r.status_code == 302
        state = provider.seen[-1].state
        r = await c.get("/v1/auth/callback/github", params={"code": "good", "state": state})
        assert r.status_code == 302 and r.headers["location"] == SITE  # open redirect refused
        assert "t12a_session" in r.headers["set-cookie"]
        # The state is single-use (replayed callback).
        r = await c.get("/v1/auth/callback/github", params={"code": "good", "state": state})
        assert r.status_code == 400 and code(r) == "TWR-AUTH-010"
        methods = (await c.get("/v1/auth/methods")).json()
        assert [m["kind"] for m in methods] == ["github"]
        r = await c.delete(f"/v1/auth/methods/github/{methods[0]['id']}")
        assert code(r) == "TWR-AUTH-014"  # last method
    async with db.session() as s:
        assert (
            await s.scalar(select(Account.display_name).where(Account.id.not_in(TEST_ACCOUNT_IDS)))
        ) == "octo"
    # Sign-ups per network are limited.
    for i in range(5):
        provider.subject = f"new-{i}"
        async with browser(app) as c:
            await c.get("/v1/auth/login/github")
            r = await c.get(
                "/v1/auth/callback/github",
                params={"code": "good", "state": provider.seen[-1].state},
            )
    assert "error=TWR-AUTH-018" in r.headers["location"]


async def test_linking_needs_a_recent_sign_in_and_is_exclusive(app: Any, db: Database) -> None:
    provider = FakeProvider("9001")
    app.state.identity_providers = {"github": provider}
    cookies = await web_cookies(db, ALICE, secure=False)
    async with browser(app, cookies) as c:
        r = await c.get("/v1/auth/login/github", params={"link": "true"})
        assert r.status_code == 302
        await c.get(
            "/v1/auth/callback/github", params={"code": "good", "state": provider.seen[-1].state}
        )
        kinds = sorted(m["kind"] for m in (await c.get("/v1/auth/methods")).json())
        assert kinds == ["discord", "github"]
        async with db.transaction() as s:
            await s.execute(
                update(AuthSession).values(created_at=datetime.now(UTC) - timedelta(hours=2))
            )
        r = await c.get("/v1/auth/login/github", params={"link": "true"})
        assert code(r) == "TWR-AUTH-015"
    async with browser(app, await web_cookies(db, BOB, secure=False)) as c:
        await c.get("/v1/auth/login/github", params={"link": "true"})
        r = await c.get(
            "/v1/auth/callback/github", params={"code": "good", "state": provider.seen[-1].state}
        )
        assert "error=TWR-AUTH-013" in r.headers["location"]  # identity belongs to Alice


async def test_passkey_sign_in(app: Any, db: Database) -> None:
    key = SoftKey("site.test", SITE)
    async with browser(app, await web_cookies(db, ALICE, secure=False)) as c:
        await _register_key(c, key, passkey=True)
    async with browser(app) as c:
        opts = (await c.post("/v1/auth/passkey/options")).json()
        r = await c.post(
            "/v1/auth/passkey",
            json={
                "handle": opts["handle"],
                "credential": key.sign(opts["options"]["challenge"]),
            },
        )
        assert r.status_code == 200, r.text
        assert (await c.get("/v1/auth/session")).json()["account_id"] == str(
            await account_for(db, ALICE)
        )


# --- OAuth authorization server --------------------------------------------------------------


async def _authorize(
    c: httpx.AsyncClient, client_id: str, verifier: str, **extra: str
) -> httpx.Response:
    params = {
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": "http://127.0.0.1:9999/cb",
        "code_challenge": pkce_challenge(verifier),
        "code_challenge_method": "S256",
        "state": "xyz",
        "resource": f"{GATE}/mcp",
        **extra,
    }
    return await c.get("/oauth/authorize", params=params)


async def test_oauth_flow_audience_rotation_and_no_critical(app: Any, db: Database) -> None:
    async with browser(app) as c:
        meta = (await c.get("/.well-known/oauth-authorization-server")).json()
        assert meta["code_challenge_methods_supported"] == ["S256"]
        assert meta["client_id_metadata_document_supported"] is True
        reg = await c.post(
            "/oauth/register",
            json={"client_name": "Test MCP", "redirect_uris": ["http://127.0.0.1:9999/cb"]},
        )
        assert reg.status_code == 201
        client_id = reg.json()["client_id"]
        bad = await c.post("/oauth/register", json={"redirect_uris": ["http://evil.test/cb"]})
        assert bad.json()["error"] == "invalid_redirect_uri"
        # Extra grant types (as in Claude's metadata document) are ignored, but
        # authorization_code is required.
        uris = ["http://127.0.0.1:9999/cb"]
        jwt = "urn:ietf:params:oauth:grant-type:jwt-bearer"
        extra = {"redirect_uris": uris, "grant_types": ["authorization_code", jwt]}
        assert (await c.post("/oauth/register", json=extra)).status_code == 201
        none = await c.post("/oauth/register", json={"redirect_uris": uris, "grant_types": [jwt]})
        assert none.json()["error"] == "invalid_client_metadata"
    verifier = "v" * 50
    async with browser(app, await web_cookies(db, OWNER)) as c:
        # Unregistered redirect URI: error page, never a redirect.
        r = await _authorize(c, client_id, verifier, redirect_uri="https://evil.test/cb")
        assert r.status_code == 400 and "text/html" in r.headers["content-type"]
        r = await _authorize(c, client_id, verifier, code_challenge_method="plain")
        assert r.status_code == 302 and "error=invalid_request" in r.headers["location"]
        page = await _authorize(c, client_id, verifier)
        assert page.status_code == 200 and "Authorize access" in page.text
        assert page.headers["x-frame-options"] == "DENY"
        assert page.headers["referrer-policy"] == "same-origin"  # keeps Origin on POST
        # form-action also governs the redirect back to the client.
        assert "form-action 'self' http://127.0.0.1:9999" in page.headers["content-security-policy"]
        handle = page.text.split("name=handle value='")[1].split("'")[0]
        r = await c.post(
            "/oauth/authorize/decision",
            content=f"handle={handle}&decision=approve",
            headers={"Content-Type": "application/x-www-form-urlencoded", "Origin": GATE},
        )
        assert r.status_code == 302
        location = httpx.URL(r.headers["location"])
        auth_code = location.params["code"]
        assert location.params["state"] == "xyz" and location.params["iss"] == GATE
    async with browser(app) as c:
        form = {
            "grant_type": "authorization_code",
            "client_id": client_id,
            "code": auth_code,
            "redirect_uri": "http://127.0.0.1:9999/cb",
            "code_verifier": "w" * 50,
        }
        r = await c.post("/oauth/token", data=form)
        assert r.json()["error"] == "invalid_grant"  # wrong PKCE verifier burns the code
        assert (await c.post("/oauth/token", data={**form, "code_verifier": verifier})).json()[
            "error"
        ] == "invalid_grant"
    # A fresh code, exchanged properly.
    async with browser(app, await web_cookies(db, OWNER)) as c:
        page = await _authorize(c, client_id, verifier)
        handle = page.text.split("name=handle value='")[1].split("'")[0]
        r = await c.post(
            "/oauth/authorize/decision",
            content=f"handle={handle}&decision=approve",
            headers={"Content-Type": "application/x-www-form-urlencoded", "Origin": GATE},
        )
        auth_code = httpx.URL(r.headers["location"]).params["code"]
    async with browser(app) as c:
        r = await c.post(
            "/oauth/token", data={**form, "code": auth_code, "code_verifier": verifier}
        )
        tokens = r.json()
        assert r.status_code == 200 and tokens["token_type"] == "Bearer"
        bearer = {"Authorization": f"Bearer {tokens['access_token']}"}
        # Issued for the MCP resource: refused by the REST API (audience).
        r = await c.get("/v1/me", headers=bearer)
        assert r.status_code == 401
        # Refresh rotation; reusing the old refresh token revokes the family.
        refresh = {
            "grant_type": "refresh_token",
            "client_id": client_id,
            "refresh_token": tokens["refresh_token"],
        }
        new = (await c.post("/oauth/token", data=refresh)).json()
        assert new["refresh_token"] != tokens["refresh_token"]
        assert (await c.post("/oauth/token", data=refresh)).json()["error"] == "invalid_grant"
        again = {**refresh, "refresh_token": new["refresh_token"]}
        assert (await c.post("/oauth/token", data=again)).json()["error"] == "invalid_grant"
    # The whole family is revoked, the last access token included.
    from tower.core.domain.errors import Unauthenticated

    with pytest.raises(Unauthenticated):
        await app.state.resolver.resolve_access_token(
            new["access_token"], frozenset({f"{GATE}/mcp"})
        )


async def test_oauth_access_token_never_carries_critical(app: Any, db: Database) -> None:
    from tower.core.usecases import oauth as uc

    owner = await account_for(db, OWNER)
    async with db.transaction() as s:
        tokens = await uc._issue(
            s,
            account_id=owner,
            client_id="c",
            audience=GATE,
            access_ttl=60,
            refresh_days=1,
            family=None,
        )
    async with browser(app) as c:
        bearer = {"Authorization": f"Bearer {tokens.access_token}"}
        assert (await c.get("/v1/me", headers=bearer)).status_code == 200
        r = await c.post("/v1/roles", json={"name": "Via MCP"}, headers=bearer)
        assert r.status_code == 403 and code(r) == "TWR-AUTH-006"
        r = await c.get("/v1/auth/session", headers=bearer)
        assert r.json()["channel"] == "oauth" and not r.json()["secure"]


async def test_client_metadata_document_is_fetched_safely(app: Any, db: Database) -> None:
    """SSRF: a client_id URL pointing at a private address is refused by the fetcher."""
    async with browser(app, await web_cookies(db, OWNER, secure=False)) as c:
        for url in (
            "https://127.0.0.1/meta.json",
            "https://localhost/meta.json",
            "https://10.0.0.1/m",
        ):
            r = await _authorize(c, url, "v" * 50)
            assert r.status_code == 400 and "Authorization error" in r.text


# --- Remote execution -------------------------------------------------------------------------


async def test_ops_signature_flow_and_executor_checks(app: Any, db: Database) -> None:
    from tower.core.usecases.ops import ops_mac
    from tower.services.ops import executor

    signing_key = "ops-secret"
    key = SoftKey("site.test", SITE)
    async with browser(app, await web_cookies(db, OWNER, secure=False)) as c:
        cred_id = await _register_key(c, key)
        assert (await _open_secure(c, key)).status_code == 200
        r = await c.post(
            "/v1/ops/commands", json={"kind": "sql", "mode": "read", "body": "select 41 + 1 as n"}
        )
        assert r.status_code == 201, r.text
        cmd = r.json()
        opts = await c.post(f"/v1/ops/commands/{cmd['id']}/options")
        assert code(opts) == "TWR-OPS-007"  # key not trusted yet
        async with db.transaction() as s:  # tower ops trust-key (ops replica)
            cred = await s.get(WebAuthnCredential, int(cred_id))
            assert cred is not None
            cred.ops_mac = ops_mac(
                signing_key, cred.account_id, cred.credential_id, cred.public_key
            )
        opts = (await c.post(f"/v1/ops/commands/{cmd['id']}/options")).json()
        r = await c.post(
            f"/v1/ops/commands/{cmd['id']}/signatures",
            json={"credential": key.sign(opts["challenge"])},
        )
        assert r.status_code == 200 and r.json()["status"] == "queued", r.text

    class Ctx:
        def __init__(self, payload: dict[str, Any], settings: Any) -> None:
            self.job = type("J", (), {"payload": payload, "id": 1})()
            self.db = db
            self.settings = settings
            import structlog

            self.log = structlog.get_logger()

    settings = _settings(ops_signing_key=signing_key)
    ctx = Ctx({"command_id": int(cmd["id"]), "stage": "run"}, settings)
    # A compromised gate rewrites the body after signing: the executor refuses it.
    from tower.core.models.login import OpsCommand

    async with db.transaction() as s:
        await s.execute(update(OpsCommand).values(body="drop table accounts"))
    await executor.execute(ctx)  # type: ignore[arg-type]
    async with db.session() as s:
        row = await s.get(OpsCommand, int(cmd["id"]))
        assert row is not None and row.status == "rejected"
    async with db.transaction() as s:  # restore and requeue: the signature now matches
        await s.execute(update(OpsCommand).values(body="select 41 + 1 as n", status="queued"))
    await executor.execute(ctx)  # type: ignore[arg-type]
    async with db.session() as s:
        row = await s.get(OpsCommand, int(cmd["id"]))
        assert row is not None and row.status == "succeeded", row and row.error
        assert row.result is not None and row.result["rows"] == [[42]]
    # Replay of the same signed stage (row reset by a compromised gate): refused.
    async with db.transaction() as s:
        await s.execute(update(OpsCommand).values(status="queued"))
    await executor.execute(ctx)  # type: ignore[arg-type]
    async with db.session() as s:
        row = await s.get(OpsCommand, int(cmd["id"]))
        assert row is not None and row.status == "rejected"


async def test_ops_write_preview_then_commit(app: Any, db: Database) -> None:
    from tower.core.models.login import OpsCommand
    from tower.core.usecases.ops import ops_mac
    from tower.services.ops import executor

    key = SoftKey("site.test", SITE)
    async with browser(app, await web_cookies(db, OWNER, secure=False)) as c:
        cred_id = await _register_key(c, key)
        await _open_secure(c, key)
        async with db.transaction() as s:
            cred = await s.get(WebAuthnCredential, int(cred_id))
            assert cred is not None
            cred.ops_mac = ops_mac("k", cred.account_id, cred.credential_id, cred.public_key)
        body = "update accounts set display_name = 'renamed'"
        cmd = (
            await c.post("/v1/ops/commands", json={"kind": "sql", "mode": "write", "body": body})
        ).json()
        assert cmd["stage"] == "preview"

        async def sign_and_run(stage: str) -> OpsCommand:
            opts = (await c.post(f"/v1/ops/commands/{cmd['id']}/options")).json()
            r = await c.post(
                f"/v1/ops/commands/{cmd['id']}/signatures",
                json={"credential": key.sign(opts["challenge"])},
            )
            assert r.json()["status"] == "queued", r.text
            ctx = type(
                "C",
                (),
                {
                    "job": type(
                        "J", (), {"payload": {"command_id": int(cmd["id"]), "stage": stage}}
                    )(),
                    "db": db,
                    "settings": _settings(ops_signing_key="k"),
                    "log": __import__("structlog").get_logger(),
                },
            )()
            await executor.execute(ctx)
            async with db.session() as s:
                row = await s.get(OpsCommand, int(cmd["id"]))
                assert row is not None
                return row

        row = await sign_and_run("preview")
        assert row.status == "previewed" and row.stage == "commit" and row.preview is not None
        async with db.session() as s:
            assert (
                await s.scalar(
                    select(Account.display_name).where(Account.id.not_in(TEST_ACCOUNT_IDS))
                )
            ) is None  # rolled back
        row = await sign_and_run("commit")
        assert row.status == "succeeded", row.error
        async with db.session() as s:
            assert (
                await s.scalar(
                    select(Account.display_name).where(Account.id.not_in(TEST_ACCOUNT_IDS))
                )
            ) == "renamed"


async def test_four_eyes_with_two_trusted_holders(
    app: Any,
    db: Database,
    make_token: TokenFactory,
    add_staff: Callable[..., Coroutine[Any, Any, None]],
) -> None:
    from tower.core.usecases.ops import ops_mac, required_signers

    for discord_id in (OWNER, ALICE):
        account = await account_for(db, discord_id)
        async with db.transaction() as s:
            s.add(
                WebAuthnCredential(
                    account_id=account,
                    credential_id=os.urandom(16),
                    public_key=b"pk",
                    ops_mac=ops_mac("k", account, b"x", b"pk"),
                )
            )
    async with db.session() as s:
        assert await required_signers(s) == 2
