"""Roles area of the bot: roles, member, audit and help cards (fake gate, no database)."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from tower.core.domain.security import GRANTABLE_PERMISSIONS
from tower.intercom.gate_client import GateClient
from tower.intercom.handlers import Reply, Select, team
from tower.intercom.handlers import factcheck as fc
from tower.intercom.handlers import roles as h
from tower.intercom.i18n import CATALOGS, has
from tower.intercom.ui import render

from .intercom_ui import assert_persistent

ME = 100
TARGET = 200
GRANTABLE = {p.value for p in GRANTABLE_PERMISSIONS}
ROLE_ID = "11111111-2222-3333-4444-555555555555"


def account(
    discord_id: int,
    *,
    owner: bool = False,
    roles: list[dict[str, Any]] | None = None,
    allowed: list[str] | None = None,
    denied: list[str] | None = None,
) -> dict[str, Any]:
    allowed, denied = allowed or [], denied or []
    return {
        "id": f"a{discord_id}",
        "display_name": f"M{discord_id}",
        "status": "active",
        "discord_id": str(discord_id),
        "is_owner": owner,
        "rank": 1 << 30 if owner else 0,
        "roles": roles or [],
        "allowed": allowed,
        "denied": denied,
        "effective_permissions": sorted(GRANTABLE) if owner else sorted(set(allowed) - set(denied)),
    }


def role(
    role_id: str, name: str, position: int, perms: list[str], kind: str = "custom"
) -> dict[str, Any]:
    return {
        "id": role_id,
        "name": name,
        "kind": kind,
        "position": position,
        "public": False,
        "permissions": perms,
        "members": 2,
    }


class FakeGate:
    """A tiny in-memory gate behind ``httpx.MockTransport`` (real ``GateClient``)."""

    def __init__(self, me_perms: list[str], *, me_owner: bool = False) -> None:
        self.me_perms = me_perms
        self.me_owner = me_owner
        self.roles: list[dict[str, Any]] = [
            role(ROLE_ID, "Reviewers", 10, ["cases:read", "cases:review"]),
            role("22", "Editors", 20, ["cases:decide"]),
            role("1", "Base", 0, ["cases:create"], kind="base"),
        ]
        self.accounts: dict[int, dict[str, Any]] = {
            ME: account(ME, owner=me_owner),
            TARGET: account(TARGET, allowed=["usage:read", "cases:read"]),
        }
        self.audit: list[dict[str, Any]] = []
        self.calls: list[tuple[str, str, Any]] = []
        self.client = GateClient(
            "http://gate",
            "t",
            http=httpx.AsyncClient(
                transport=httpx.MockTransport(self.handle), base_url="http://gate"
            ),
        )

    def error(self, status: int, code: str) -> httpx.Response:
        return httpx.Response(status, json={"error": {"code": code, "message": "x"}})

    def by_account_id(self, account_id: str) -> dict[str, Any] | None:
        return next((a for a in self.accounts.values() if a["id"] == account_id), None)

    def handle(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content) if request.content else None
        self.calls.append((request.method, request.url.path, body))
        parts = request.url.path.strip("/").split("/")
        method = request.method
        if parts == ["v1", "me"]:
            held = sorted(GRANTABLE) if self.me_owner else self.me_perms
            return httpx.Response(200, json={**self.accounts[ME], "actor_permissions": held})
        if parts[:3] == ["v1", "accounts", "discord"]:
            did = int(parts[3])
            return httpx.Response(200, json=self.accounts.setdefault(did, account(did)))
        if parts[:2] == ["v1", "accounts"] and len(parts) == 3:
            found_account = self.by_account_id(parts[2])
            if found_account is None:
                return self.error(404, "TWR-ACC-001")
            return httpx.Response(200, json=found_account)
        if parts[:2] == ["v1", "accounts"] and len(parts) == 4:
            target = self.by_account_id(parts[2])
            if target is None:
                return self.error(404, "TWR-ACC-001")
            if parts[3] == "roles":
                assert body is not None
                known = {r["id"]: r for r in self.roles}
                current = [r for r in target["roles"] if r["id"] not in body["remove"]]
                current += [known[i] for i in body["add"] if i in known]
                target["roles"] = current
            else:
                assert body is not None
                for perm, state in body["changes"].items():
                    for key in ("allowed", "denied"):
                        target[key] = [p for p in target[key] if p != perm]
                    if state:
                        target["allowed" if state == "allow" else "denied"].append(perm)
                target["effective_permissions"] = sorted(
                    set(target["allowed"]) - set(target["denied"])
                )
            return httpx.Response(200, json=target)
        if parts == ["v1", "roles"]:
            if method == "POST":
                assert body is not None
                new = role("99", body["name"], 1, body["permissions"])
                self.roles.append(new)
                return httpx.Response(201, json=new)
            return httpx.Response(200, json={"items": self.roles})
        if parts[:2] == ["v1", "roles"]:
            found = next((r for r in self.roles if r["id"] == parts[2]), None)
            if found is None:
                return self.error(404, "TWR-ACC-004")
            if method == "DELETE":
                self.roles.remove(found)
                return httpx.Response(204)
            found.update(body or {})
            return httpx.Response(200, json=found)
        if parts == ["v1", "audit"]:
            return httpx.Response(200, json={"items": self.audit, "next_before": None})
        raise AssertionError(request.url)

    def writes(self) -> list[tuple[str, str, Any]]:
        return [c for c in self.calls if c[0] in ("PUT", "POST", "PATCH", "DELETE")]

    def patches(self, suffix: str) -> list[Any]:
        return [c[2] for c in self.calls if c[0] == "PATCH" and c[1].endswith(suffix)]


def selects(reply: Reply) -> dict[str, Select]:
    return {f.control.custom_id: f.control for f in reply.fields if isinstance(f.control, Select)}


def components(reply: Reply) -> int:
    return sum(1 for _ in render.layout(reply).walk_children())


# --- catalogue and pure rules --------------------------------------------------------
def test_catalogue_covers_exactly_the_grantable_permissions() -> None:
    assert team.ALL_PERMISSIONS == GRANTABLE
    assert len([p for c in team.CATEGORIES for p in c.permissions]) == len(team.ALL_PERMISSIONS)
    assert all(len(c.permissions) <= 25 for c in team.CATEGORIES)


@pytest.mark.parametrize("locale", ["en", "fr"])
def test_every_permission_command_and_category_is_translated(locale: str) -> None:
    for cat in team.CATEGORIES:
        assert has(locale, f"team.cat.{cat.id}")
        for p in cat.permissions:
            for kind in ("label", "desc"):
                text = CATALOGS[locale][f"team.perm.{p}.{kind}"]
                assert 0 < len(text) <= 100
    for area, commands in team.COMMAND_AREAS:
        assert has(locale, f"help.area.{area}")
        for command in commands:
            assert has(locale, f"help.cmd.{command}")


def test_new_permissions_ignores_forged_values() -> None:
    new = team.new_permissions(
        current={"cases:read", "usage:read"},
        options=("cases:read", "cases:create"),
        selected=["cases:create", "roles:manage"],
    )
    assert new == {"usage:read", "cases:create"}


def test_command_map_uses_the_new_permission_names() -> None:
    assert team.command_allowed("brand-new", set())
    assert not team.command_allowed("roles", {"users:read"})
    assert team.command_allowed("roles", {"roles:manage"})
    assert team.command_allowed("member", {"users:read"})
    assert team.command_allowed("audit", {"audit:read"})
    assert team.command_allowed("factcheck", {"factcheck:ai_request"})
    assert not team.command_allowed("factcheck", {"factcheck:request"})
    assert not {"team", "rank", "unrank", "permissions"} & set(team.COMMAND_PERMISSIONS)


# --- /help ---------------------------------------------------------------------------
@pytest.mark.parametrize("locale", ["en", "fr"])
async def test_help_lists_only_usable_commands(locale: str) -> None:
    fake = FakeGate(["watchlist:read", "usage:read"])
    reply = await team.help_card(fake.client, ME, locale)
    assert "/watchlist list" in reply.text and "/usage" in reply.text
    assert "/watchlist add" not in reply.text and "/roles" not in reply.text
    assert "/help" in reply.text


async def test_help_for_owner_fits_one_message() -> None:
    for locale in ("en", "fr"):
        fake = FakeGate([], me_owner=True)
        reply = await team.help_card(fake.client, ME, locale)
        for command in ("/roles", "/member", "/audit", "/registry set-control"):
            assert command in reply.text
        assert "/rank" not in reply.text and "/team" not in reply.text
        assert sum(len(i) for i in reply.items) < 3600


# --- /roles --------------------------------------------------------------------------
async def test_roles_list_is_sorted_and_opens_custom_roles_only() -> None:
    fake = FakeGate(["roles:manage"])
    reply = await h.roles_list(fake.client, ME, "en")
    assert [i.split(" · ")[0] for i in reply.items] == ["**Editors**", "**Reviewers**", "**Base**"]
    assert "public" in reply.items[0] or "private" in reply.items[0]
    assert "base role" in reply.items[2]
    assert_persistent(reply)
    assert [o.value for o in selects(reply)[h.CID_ROLES_OPEN].options] == ["22", ROLE_ID]
    assert reply.buttons[0].custom_id == h.CID_ROLES_NEW


async def test_roles_list_denied_is_an_error_card() -> None:
    class Denied(FakeGate):
        def handle(self, request: httpx.Request) -> httpx.Response:
            return self.error(403, "TWR-AUTH-005")

    reply = await h.roles_list(Denied([]).client, ME, "fr")
    assert reply.accent == "warning" and "TWR-AUTH-005" in reply.footer


async def test_secure_session_required_shows_a_clear_message() -> None:
    class Secure(FakeGate):
        def handle(self, request: httpx.Request) -> httpx.Response:
            return self.error(403, "TWR-AUTH-006")

    reply = await h.roles_list(Secure([]).client, ME, "en")
    assert "TWR-AUTH-006" in reply.footer and reply.accent == "warning"
    assert "secure session on the Seat 12A website" in reply.text
    assert "TWR-AUTH-006" not in reply.text


async def test_role_panel_for_owner_offers_every_category_within_the_v2_limit() -> None:
    fake = FakeGate([], me_owner=True)
    reply = await h.role_panel(fake.client, ME, "en", ROLE_ID, notice="Permissions saved.")
    assert_persistent(reply)
    sel = selects(reply)
    assert len(sel) == len(team.CATEGORIES) and not any(s.disabled for s in sel.values())
    cases = sel[h.cid_role_perm(ROLE_ID, "cases")]
    assert {o.value for o in cases.options if o.default} == {"cases:read", "cases:review"}
    assert all(not b.disabled for b in reply.buttons) and len(reply.buttons) == 5
    assert components(reply) <= 40


async def test_role_panel_offers_only_what_the_actor_holds() -> None:
    fake = FakeGate(["roles:manage", "usage:read", "errors:read"])
    reply = await h.role_panel(fake.client, ME, "fr", ROLE_ID)
    sel = selects(reply)
    assert [o.value for o in sel[h.cid_role_perm(ROLE_ID, "supervision")].options] == [
        "usage:read",
        "errors:read",
    ]
    assert h.cid_role_perm(ROLE_ID, "watchlist") not in sel
    # the role holds cases:read / cases:review which the actor does not: locked, not offered
    assert h.cid_role_perm(ROLE_ID, "cases") not in sel


async def test_role_panel_read_only_and_protected_roles() -> None:
    fake = FakeGate(["users:read"])
    reply = await h.role_panel(fake.client, ME, "en", ROLE_ID)
    assert all(s.disabled for s in selects(reply).values())
    assert all(b.disabled for b in reply.buttons[1:])
    owner = FakeGate([], me_owner=True)
    base = await h.role_panel(owner.client, ME, "en", "1")
    assert all(b.disabled for b in base.buttons[1:])
    assert not any(s.disabled for s in selects(base).values())
    missing = await h.role_panel(owner.client, ME, "en", "nope")
    assert "TWR-ACC-004" in missing.footer


async def test_role_set_category_computes_new_list_and_rerenders() -> None:
    fake = FakeGate([], me_owner=True)
    reply = await h.role_set_category(
        fake.client, ME, "en", ROLE_ID, "cases", ["cases:create", "cases:review"]
    )
    assert fake.patches(f"/roles/{ROLE_ID}") == [{"permissions": ["cases:create", "cases:review"]}]
    assert reply.footer
    assert_persistent(reply)


async def test_role_set_category_ignores_values_the_actor_may_not_change() -> None:
    fake = FakeGate(["roles:manage", "cases:create"])
    await h.role_set_category(
        fake.client, ME, "en", ROLE_ID, "cases", ["cases:create", "cases:decide", "roles:manage"]
    )
    # cases:read / cases:review are not held: kept; cases:decide is forged: ignored
    assert fake.patches(f"/roles/{ROLE_ID}") == [
        {"permissions": ["cases:create", "cases:read", "cases:review"]}
    ]


async def test_role_set_category_without_change_or_unknown_category_writes_nothing() -> None:
    fake = FakeGate([], me_owner=True)
    same = await h.role_set_category(
        fake.client, ME, "en", ROLE_ID, "cases", ["cases:read", "cases:review"]
    )
    bad = await h.role_set_category(fake.client, ME, "en", ROLE_ID, "nope", [])
    assert not fake.writes() and not same.footer and bad.accent == "warning"


async def test_role_create_rename_move_toggle() -> None:
    fake = FakeGate(["roles:manage"])
    created = await h.role_create(fake.client, ME, "en", " Moderators ")
    assert created.accent == "success" and "Moderators" in created.text
    assert_persistent(created)
    assert ("POST", "/v1/roles", {"name": "Moderators", "permissions": [], "public": False}) in (
        fake.writes()
    )
    renamed = await h.role_rename(fake.client, ME, "en", ROLE_ID, "Checkers")
    assert renamed.title == "Checkers" and fake.patches(f"/roles/{ROLE_ID}")[-1] == {
        "name": "Checkers"
    }
    await h.role_move(fake.client, ME, "en", ROLE_ID, " 15 ")
    assert fake.patches(f"/roles/{ROLE_ID}")[-1] == {"position": 15}
    await h.role_toggle_public(fake.client, ME, "en", ROLE_ID)
    assert fake.patches(f"/roles/{ROLE_ID}")[-1] == {"public": True}
    before = len(fake.writes())
    bad = await h.role_move(fake.client, ME, "en", ROLE_ID, "high")
    assert bad.accent == "warning" and len(fake.writes()) == before


async def test_role_delete_needs_confirmation() -> None:
    fake = FakeGate(["roles:manage"])
    ask = await h.role_delete_confirm(fake.client, ME, "en", ROLE_ID)
    assert ask.accent == "warning" and len(ask.buttons) == 2
    assert_persistent(ask)
    assert not fake.writes()
    done = await h.role_delete_do(fake.client, ME, "en", ROLE_ID)
    assert ("DELETE", f"/v1/roles/{ROLE_ID}", None) in fake.writes()
    assert done.footer and ROLE_ID not in done.text
    assert_persistent(done)


# --- /member -------------------------------------------------------------------------
async def test_member_panel_gets_the_account_then_shows_the_three_states() -> None:
    fake = FakeGate(["users:read", "roles:manage", "permissions:manage_others", "usage:read"])
    fake.accounts[TARGET] = account(
        TARGET,
        roles=[fake.roles[0]],
        allowed=["usage:read"],
        denied=["cases:read"],
    )
    reply = await h.member_panel(fake.client, ME, "en", TARGET)
    assert ("PUT", f"/v1/accounts/discord/{TARGET}", None) in fake.writes()
    assert "<@200>" in reply.body
    text = reply.text
    assert "Reviewers" in text and "Read usage" in text and "Read cases" in text
    sel = selects(reply)
    assert [o.value for o in sel[h.cid_member("radd", TARGET)].options] == ["22"]
    assert [o.value for o in sel[h.cid_member("rdel", TARGET)].options] == [ROLE_ID]
    assert len(sel[h.cid_member("pcat", TARGET)].options) == len(team.CATEGORIES)
    assert not any(s.disabled for s in sel.values())
    assert_persistent(reply)


async def test_member_panel_is_read_only_without_rights() -> None:
    fake = FakeGate(["users:read"])
    reply = await h.member_panel(fake.client, ME, "fr", TARGET)
    assert all(s.disabled for s in selects(reply).values())
    owner = FakeGate([], me_owner=True)
    owner.accounts[TARGET] = account(TARGET, owner=True)
    shown = await h.member_panel(owner.client, ME, "en", TARGET)
    assert "cannot be changed" in shown.footer


async def test_member_roles_sends_add_and_remove() -> None:
    fake = FakeGate(["users:read", "roles:manage"])
    reply = await h.member_roles(fake.client, ME, "en", TARGET, add=["22"])
    assert fake.patches("/roles") == [{"add": ["22"], "remove": []}]
    assert "Editors" in reply.text and reply.footer
    await h.member_roles(fake.client, ME, "en", TARGET, remove=["22"])
    assert fake.patches("/roles")[-1] == {"add": [], "remove": ["22"]}


async def test_member_category_card_and_three_button_choice() -> None:
    fake = FakeGate(["permissions:manage_others", "usage:read", "errors:read"])
    fake.accounts[TARGET] = account(TARGET, allowed=["usage:read"], denied=["errors:read"])
    card = await h.member_category(fake.client, ME, "en", TARGET, "supervision")
    assert len(card.items) == len(team.category("supervision").permissions)  # type: ignore[union-attr]
    assert [o.value for o in selects(card)[h.cid_member("pperm", TARGET)].options] == [
        "usage:read",
        "errors:read",
    ]
    assert_persistent(card)
    choice = await h.member_choice(fake.client, ME, "en", TARGET, "usage:read")
    assert [b.custom_id for b in choice.buttons[:3]] == [
        h.cid_member_set(TARGET, s, "usage:read") for s in ("allow", "deny", "inherit")
    ]
    assert [b.disabled for b in choice.buttons[:3]] == [True, False, False]  # current: allow
    assert choice.buttons[3].custom_id == h.cid_member_pick(TARGET, "supervision")
    assert_persistent(choice)


async def test_member_choice_refuses_a_permission_the_actor_does_not_hold() -> None:
    fake = FakeGate(["permissions:manage_others", "usage:read"])
    forged = await h.member_choice(fake.client, ME, "en", TARGET, "errors:manage")
    unknown = await h.member_choice(fake.client, ME, "en", TARGET, "nope:nope")
    assert forged.accent == "warning" and unknown.accent == "warning"
    assert not fake.patches("/permissions")


async def test_member_set_maps_the_three_states() -> None:
    fake = FakeGate(["permissions:manage_others", "usage:read"])
    allowed = await h.member_set(fake.client, ME, "en", TARGET, "allow", "usage:read")
    assert fake.patches("/permissions")[-1] == {"changes": {"usage:read": "allow"}}
    assert allowed.footer
    await h.member_set(fake.client, ME, "en", TARGET, "deny", "usage:read")
    assert fake.patches("/permissions")[-1] == {"changes": {"usage:read": "deny"}}
    reply = await h.member_set(fake.client, ME, "en", TARGET, "inherit", "usage:read")
    assert fake.patches("/permissions")[-1] == {"changes": {"usage:read": None}}
    assert_persistent(reply)
    before = len(fake.writes())
    for state, perm in (("maybe", "usage:read"), ("allow", "nope")):
        bad = await h.member_set(fake.client, ME, "en", TARGET, state, perm)
        assert bad.accent == "warning"
    assert len(fake.writes()) == before


async def test_gate_refusal_is_shown_as_is() -> None:
    class Refusing(FakeGate):
        def handle(self, request: httpx.Request) -> httpx.Response:
            if request.method == "PATCH":
                return self.error(403, "TWR-ACC-003")
            return super().handle(request)

    fake = Refusing(["permissions:manage_others", "roles:manage", "usage:read"])
    reply = await h.member_set(fake.client, ME, "en", TARGET, "allow", "usage:read")
    assert "TWR-ACC-003" in reply.footer
    reply = await h.member_roles(fake.client, ME, "fr", TARGET, add=["22"])
    assert "TWR-ACC-003" in reply.footer and reply.accent == "error"


# --- /audit --------------------------------------------------------------------------
async def test_audit_card_is_compact_and_filters_by_account() -> None:
    fake = FakeGate(["audit:read"])
    fake.audit = [
        {
            "id": str(i),
            "created_at": "2026-12-01T10:00:00Z",
            "actor": "account:a100@intercom",
            "account_id": "a200",
            "channel": "intercom",
            "action": "account.permissions.change",
            "outcome": "success",
            "target_type": "account",
            "target_id": "a200",
            "critical": i == 0,
        }
        for i in range(12)
    ]
    reply = await h.audit_card(fake.client, ME, "en")
    assert len(reply.items) == 10 and "account:a100" in reply.items[0]
    assert "@intercom" not in reply.items[0] and "2026-12-01 10:00" in reply.items[0]
    scoped = await h.audit_card(fake.client, ME, "fr", TARGET)
    assert scoped.body.startswith("<@200>")
    paths = [c for c in fake.calls if c[1] == "/v1/audit"]
    assert len(paths) == 2
    fake.audit = []
    assert (await h.audit_card(fake.client, ME, "en")).accent == "neutral"


# --- fact-check labels and client ----------------------------------------------------
def test_requested_by_labels() -> None:
    assert fc._who("en", "staff:1002@intercom") == "<@1002>"
    assert fc._who("en", "account:42@intercom") == "account #42"
    assert fc._who("fr", "account:42@intercom") == "compte n°42"
    long_id = "0b1c2d3e-aaaa-bbbb-cccc-1234567890ab"
    assert fc._who("en", f"account:{long_id}@intercom") == "account #0b1c2d3e"
    assert fc._who("en", "system:radar") == "automatic"


async def test_gate_client_account_and_role_requests() -> None:
    fake = FakeGate(["users:read"])
    c = fake.client
    assert (await c.me(ME))["actor_permissions"] == ["users:read"]
    assert (await c.ensure_discord_account(ME, "200"))["id"] == "a200"
    assert (await c.get_account(ME, "a200"))["discord_id"] == "200"
    assert len(await c.list_roles(ME)) == 3
    await c.create_role(ME, "R", permissions=["b", "a", "a"], public=True, position=3)
    await c.update_role(ME, "22", permissions=["z", "y"], public=True)
    await c.delete_role(ME, "22")
    await c.change_account_roles(ME, "a200", add=["1"])
    await c.change_account_permissions(ME, "a200", {"cases:read": None})
    await c.list_audit(ME, account_id="a200", action="x", limit=5)
    sent = fake.writes()
    assert (
        "POST",
        "/v1/roles",
        {"name": "R", "permissions": ["a", "b"], "public": True, "position": 3},
    ) in sent
    assert ("PATCH", "/v1/roles/22", {"permissions": ["y", "z"], "public": True}) in sent
    assert ("DELETE", "/v1/roles/22", None) in sent
    assert ("PATCH", "/v1/accounts/a200/roles", {"add": ["1"], "remove": []}) in sent
    assert ("PATCH", "/v1/accounts/a200/permissions", {"changes": {"cases:read": None}}) in sent
