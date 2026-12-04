"""Accounts, roles, three-state personal permissions, hierarchy and the action log."""

from __future__ import annotations

from datetime import date

import pytest
from sqlalchemy import select, text

from tower.core.db.database import Database
from tower.core.domain import error_codes as ec
from tower.core.domain.errors import Conflict, PermissionDenied
from tower.core.domain.security import (
    GRANTABLE_PERMISSIONS,
    OWNER_RANK,
    Actor,
    Permission,
    check_rank,
    effective_permissions,
    to_permission,
)
from tower.core.events import audit
from tower.core.models.auth import AuditEntry, Role
from tower.core.usecases import accounts as uc
from tower.core.usecases import audit_log

P = Permission
SYSTEM = Actor.system("test")


# --- Domain -----------------------------------------------------------------------
def test_effective_permissions_deny_wins_and_owner_holds_all() -> None:
    held = effective_permissions(
        [["cases:review", "badges:read"]], ["registry:write"], ["badges:read"], is_owner=False
    )
    assert held == {P.CASE_REVIEW, P.REGISTRY_WRITE}
    assert effective_permissions([], [], ["cases:review"], is_owner=True) == GRANTABLE_PERMISSIONS


def test_legacy_names_and_removed_permissions() -> None:
    assert to_permission("staff:manage") is P.ROLES_MANAGE
    assert to_permission("staff:read") is P.USERS_READ
    assert to_permission("factcheck:request") is P.FACTCHECK_AI_REQUEST
    assert to_permission("profiles:manage") is None


def test_rank_rules() -> None:
    check_rank(3, 2, bypass=False, target_is_owner=False)
    with pytest.raises(PermissionDenied) as err:
        check_rank(2, 2, bypass=False, target_is_owner=False)
    assert err.value.error_code is ec.ACC_HIERARCHY
    check_rank(2, 5, bypass=True, target_is_owner=False)
    with pytest.raises(PermissionDenied) as err:
        check_rank(2, OWNER_RANK, bypass=True, target_is_owner=True)
    assert err.value.error_code is ec.ACC_OWNER_PROTECTED


def test_account_actor_is_bounded_by_the_service_scopes() -> None:
    bot = Actor.service("intercom", frozenset({P.CASE_REVIEW}))
    actor = Actor.account(1, frozenset({P.CASE_REVIEW, P.ROLES_MANAGE}), bot)
    assert actor.permissions == {P.CASE_REVIEW}
    assert actor.label == "account:1@intercom"


# --- Use cases --------------------------------------------------------------------
async def _account(db: Database, discord_id: int, *role_names: str) -> int:
    async with db.transaction() as s:
        account, _ = await uc.provision_discord(s, discord_id, actor_label="test")
        ids = [await s.scalar(select(Role.id).where(Role.name == n)) for n in role_names]
        await uc.set_account_roles(s, SYSTEM, account.id, add=[i for i in ids if i], admin_ids=())
        return account.id


async def _actor(db: Database, account_id: int, admin_ids: tuple[int, ...] = ()) -> Actor:
    async with db.session() as s:
        view = await uc.get_account(s, SYSTEM, account_id, admin_ids)
    perms = frozenset(P(p) for p in view.effective)
    return Actor.account(
        account_id,
        perms,
        discord_id=view.discord_id,
        is_owner=view.is_owner,
        rank=view.rank,
        channel="web",
        secure_factor="webauthn",  # secure session: critical permissions usable
    )


async def test_base_role_is_implicit_and_roles_add_up(db: Database) -> None:
    plain = await _account(db, 11)
    editor = await _account(db, 12, "Editors")
    async with db.session() as s:
        view = await uc.get_account(s, SYSTEM, plain, ())
        assert P.CASE_CREATE.value in view.effective
        assert P.CASE_DECIDE.value not in view.effective
        assert view.roles == () and view.rank == 0
        ed = await uc.get_account(s, SYSTEM, editor, ())
        assert P.CASE_DECIDE.value in ed.effective and ed.rank == 2


async def test_three_states_and_anti_escalation(db: Database) -> None:
    manager = await _account(db, 21, "Editors")
    target = await _account(db, 22, "Reviewers")
    async with db.transaction() as s:
        await uc.set_account_permissions(
            s, SYSTEM, manager, {"permissions:manage_others": "allow"}, ()
        )
    actor = await _actor(db, manager)
    async with db.transaction() as s:
        view = await uc.set_account_permissions(
            s, actor, target, {"cases:review": "deny", "registry:write": "allow"}, ()
        )
    assert view.denied == ("cases:review",) and "cases:review" not in view.effective
    assert "registry:write" in view.effective
    async with db.transaction() as s:
        view = await uc.set_account_permissions(s, actor, target, {"cases:review": None}, ())
    assert "cases:review" in view.effective and view.denied == ()
    async with db.transaction() as s:
        with pytest.raises(PermissionDenied) as err:
            await uc.set_account_permissions(s, actor, target, {"audit:read": "allow"}, ())
    assert err.value.error_code is ec.STF_ESCALATION


async def test_hierarchy_and_owner_protection(db: Database) -> None:
    reviewer = await _account(db, 31, "Reviewers")
    editor = await _account(db, 32, "Editors")
    owner = await _account(db, 33)
    async with db.transaction() as s:
        await uc.set_account_permissions(
            s,
            SYSTEM,
            reviewer,
            {"permissions:manage_others": "allow", "roles:manage": "allow"},
            (),
        )
    actor = await _actor(db, reviewer)
    async with db.transaction() as s:
        with pytest.raises(PermissionDenied) as err:
            await uc.set_account_permissions(s, actor, editor, {"cases:review": "deny"}, ())
    assert err.value.error_code is ec.ACC_HIERARCHY
    async with db.transaction() as s:
        await uc.set_account_permissions(s, SYSTEM, reviewer, {"hierarchy:bypass": "allow"}, ())
    bypass = await _actor(db, reviewer)
    async with db.transaction() as s:
        await uc.set_account_permissions(s, bypass, editor, {"cases:review": "deny"}, ())
        with pytest.raises(PermissionDenied) as err:
            await uc.set_account_permissions(s, bypass, owner, {"cases:review": "deny"}, (33,))
    assert err.value.error_code is ec.ACC_OWNER_PROTECTED
    owner_actor = await _actor(db, owner, (33,))
    assert owner_actor.is_owner and owner_actor.permissions == GRANTABLE_PERMISSIONS


async def test_role_lifecycle_positions_and_protection(db: Database) -> None:
    async with db.transaction() as s:
        mods = await uc.create_role(s, SYSTEM, name="Moderators", permissions=["users:restrict"])
        assert mods.position == 1
        roles = {r.name: r for r in await uc.list_roles(s, SYSTEM)}
        assert roles["Reviewers"].position == 2 and roles["Editors"].position == 3
        moved = await uc.update_role(s, SYSTEM, mods.id, position=3, public=True)
        assert moved.position == 3 and moved.public
        roles = {r.name: r for r in await uc.list_roles(s, SYSTEM)}
        assert (roles["Reviewers"].position, roles["Editors"].position) == (1, 2)
        with pytest.raises(Conflict) as err:
            await uc.create_role(s, SYSTEM, name="moderators")
        assert err.value.error_code is ec.ACC_ROLE_NAME_TAKEN
        with pytest.raises(Conflict) as err:
            await uc.delete_role(s, SYSTEM, roles["Contributors"].id)
        assert err.value.error_code is ec.ACC_ROLE_PROTECTED
        with pytest.raises(Exception, match="cannot be granted here"):
            await uc.update_role(s, SYSTEM, roles["Visitors"].id, permissions=["cases:create"])
        await uc.delete_role(s, SYSTEM, mods.id)
        roles = {r.name: r for r in await uc.list_roles(s, SYSTEM)}
        assert "Moderators" not in roles and roles["Editors"].position == 2


async def test_cannot_create_or_assign_roles_at_or_above_own_rank(db: Database) -> None:
    editor = await _account(db, 41, "Editors")
    target = await _account(db, 42)
    async with db.transaction() as s:
        await uc.set_account_permissions(s, SYSTEM, editor, {"roles:manage": "allow"}, ())
    actor = await _actor(db, editor)
    async with db.transaction() as s:
        reviewers = (await s.execute(select(Role.id).where(Role.name == "Reviewers"))).scalar_one()
        editors = (await s.execute(select(Role.id).where(Role.name == "Editors"))).scalar_one()
        view = await uc.set_account_roles(s, actor, target, add=[reviewers], admin_ids=())
        assert [r.name for r in view.roles] == ["Reviewers"]
        with pytest.raises(PermissionDenied) as err:
            await uc.set_account_roles(s, actor, target, add=[editors], admin_ids=())
        assert err.value.error_code is ec.ACC_HIERARCHY
        with pytest.raises(PermissionDenied):
            await uc.create_role(s, actor, name="Top", position=5)


# --- Audit log --------------------------------------------------------------------
async def test_actions_are_logged_and_critical_ones_chained(db: Database) -> None:
    account = await _account(db, 51, "Reviewers")
    async with db.transaction() as s:
        await uc.create_role(s, SYSTEM, name="Translators")
    async with db.session() as s:
        rows = (await s.scalars(select(AuditEntry).order_by(AuditEntry.id))).all()
        actions = [r.action for r in rows]
        assert actions[:3] == ["account.created", "account.roles_changed", "role.created"]
        assert all(r.critical and r.hash for r in rows)
        assert rows[1].target_id == str(account)
        assert await audit.verify_chain(s) is None
    async with db.transaction() as s:
        await s.execute(text("ALTER TABLE audit_log DISABLE TRIGGER audit_log_immutable"))
        await s.execute(text("UPDATE audit_log SET actor = 'forged' WHERE id = 2"))
        await s.execute(text("ALTER TABLE audit_log ENABLE TRIGGER audit_log_immutable"))
    async with db.session() as s:
        assert await audit.verify_chain(s) == 2


async def test_audit_log_is_insert_only(db: Database) -> None:
    await _account(db, 61)
    with pytest.raises(Exception, match="insert-only"):
        async with db.transaction() as s:
            await s.execute(text("DELETE FROM audit_log"))


async def test_reading_the_log(db: Database) -> None:
    account = await _account(db, 71)
    actor = await _actor(db, account)
    async with db.session() as s:
        own = await audit_log.list_entries(s, actor, audit_log.AuditFilter(account_id=account))
        assert own == []  # created by "test", not by the account itself
        with pytest.raises(PermissionDenied):
            await audit_log.list_entries(s, actor, audit_log.AuditFilter())
        everything = await audit_log.list_entries(s, SYSTEM, audit_log.AuditFilter(limit=1))
        assert len(everything) == 1


async def test_partitions_and_retention(db: Database) -> None:
    async with db.transaction() as s:
        await audit.ensure_partitions(s, date(2026, 12, 15))
        await s.execute(text("SELECT audit_log_create_partition('2024-01-01')"))
        dropped = await audit.drop_expired_partitions(s, date(2026, 12, 15), 24)
        assert dropped == 1
        names = set(
            (
                await s.scalars(
                    text("SELECT relname FROM pg_class WHERE relname LIKE 'audit_log_y%'")
                )
            ).all()
        )
    assert {"audit_log_y2026m12", "audit_log_y2027m01"} <= names
    assert "audit_log_y2024m01" not in names
