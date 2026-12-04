"""Accounts, roles (Discord-like) and personal permissions (three states).

Effective permissions = (permissions of the roles ∪ personal ``allow``) − personal
``deny``; every signed-in account implicitly holds the base role. Owners (accounts linked
to a Discord ID of ``TOWER_ADMIN_DISCORD_IDS``) hold everything and cannot be modified.

Rules enforced here, whatever the client (gate, bot, CLI):
- hierarchy: one manages only roles, and people whose highest role is, strictly below
  one's highest role (``hierarchy:bypass`` lifts it, never towards an owner);
- anti-escalation: one grants, denies or removes only permissions one holds (owners
  excepted; no permission bypasses it).
Every write publishes its event, which ``outbox.publish`` records in the audit log.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Collection, Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from tower.core.domain import error_codes as ec
from tower.core.domain.errors import Conflict, InvalidInput, NotFound, PermissionDenied
from tower.core.domain.security import (
    DEFAULT_ROLES,
    GRANTABLE_PERMISSIONS,
    OWNER_RANK,
    RESTRICTED_WRITE,
    VISITOR_ALLOWED,
    Actor,
    ActorKind,
    Permission,
    PermissionState,
    RoleKind,
    check_escalation,
    check_rank,
    effective_permissions,
    parse_grantable,
    to_permission,
)
from tower.core.events.outbox import publish
from tower.core.models.auth import (
    Account,
    AccountLink,
    AccountPermission,
    AccountRole,
    AccountStatus,
    Role,
)

_MAX_NAME = 100
DISCORD = "discord"


# --- Views ------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class RoleView:
    id: int
    name: str
    kind: str
    position: int
    public: bool
    permissions: tuple[str, ...]
    members: int


MAX_RESTRICTION = timedelta(days=365)


@dataclass(frozen=True, slots=True)
class AccountView:
    id: int
    display_name: str | None
    status: str
    discord_id: int | None
    is_owner: bool
    rank: int
    roles: tuple[RoleView, ...]
    """Explicit roles (the base role is implicit and not listed)."""
    allowed: tuple[str, ...]
    denied: tuple[str, ...]
    effective: tuple[str, ...]
    created_at: datetime
    restricted_until: datetime | None = None


def _values(permissions: Iterable[Permission]) -> tuple[str, ...]:
    return tuple(sorted(p.value for p in permissions))


def _role_view(role: Role, members: int = 0) -> RoleView:
    perms = {q for p in role.permissions if (q := to_permission(p)) is not None}
    return RoleView(
        role.id, role.name, role.kind, role.position, role.public, _values(perms), members
    )


async def _discord_id(session: AsyncSession, account_id: int) -> int | None:
    return await session.scalar(
        select(AccountLink.external_id).where(
            AccountLink.account_id == account_id, AccountLink.provider == DISCORD
        )
    )


async def _base_role(session: AsyncSession) -> Role | None:
    return await session.scalar(select(Role).where(Role.kind == RoleKind.BASE.value))


async def account_view(
    session: AsyncSession, account: Account, admin_ids: Collection[int]
) -> AccountView:
    discord_id = await _discord_id(session, account.id)
    is_owner = discord_id is not None and discord_id in admin_ids
    roles = (
        await session.scalars(
            select(Role)
            .join(AccountRole, AccountRole.role_id == Role.id)
            .where(AccountRole.account_id == account.id, Role.kind == RoleKind.CUSTOM.value)
            .order_by(Role.position.desc())
        )
    ).all()
    personal = (
        await session.execute(
            select(AccountPermission.permission, AccountPermission.state).where(
                AccountPermission.account_id == account.id
            )
        )
    ).all()
    allowed = sorted(p for p, s in personal if s == PermissionState.ALLOW.value)
    denied = sorted(p for p, s in personal if s == PermissionState.DENY.value)
    base = await _base_role(session)
    granted = [r.permissions for r in roles] + ([base.permissions] if base else [])
    effective = effective_permissions(granted, allowed, denied, is_owner=is_owner)
    if account.status == "banned":
        effective = frozenset()
    elif account.status == "restricted" and (
        account.restricted_until is None or account.restricted_until > datetime.now(UTC)
    ):
        effective = effective - RESTRICTED_WRITE
    rank = OWNER_RANK if is_owner else max((r.position for r in roles), default=0)
    return AccountView(
        account.id,
        account.display_name,
        account.status,
        discord_id,
        is_owner,
        rank,
        tuple(_role_view(r) for r in roles),
        tuple(allowed),
        tuple(denied),
        _values(effective),
        account.created_at,
        account.restricted_until,
    )


async def _account(session: AsyncSession, account_id: int, *, lock: bool = False) -> Account:
    stmt = select(Account).where(Account.id == account_id)
    if lock:
        stmt = stmt.with_for_update()
    account = await session.scalar(stmt)
    if account is None:
        raise NotFound("Account not found", code=ec.ACC_NOT_FOUND, account_id=str(account_id))
    return account


def _bypass(actor: Actor) -> bool:
    return actor.is_owner or actor.can(Permission.HIERARCHY_BYPASS)


def _actor_holds(actor: Actor) -> frozenset[Permission]:
    return actor.permissions & GRANTABLE_PERMISSIONS


# --- Accounts -----------------------------------------------------------------------
async def provision_discord(
    session: AsyncSession, discord_id: int, *, actor_label: str
) -> tuple[Account, bool]:
    """The account linked to a Discord ID, created on first use (``account.created``).

    Called when a person acts through the bot: every person has an account."""
    account = await session.scalar(
        select(Account)
        .join(AccountLink, AccountLink.account_id == Account.id)
        .where(AccountLink.provider == DISCORD, AccountLink.external_id == discord_id)
    )
    if account is not None:
        return account, False
    # Serialise concurrent first uses of the same Discord ID.
    await session.execute(
        select(func.pg_advisory_xact_lock(func.hashtext(f"account:discord:{discord_id}")))
    )
    account = await session.scalar(
        select(Account)
        .join(AccountLink, AccountLink.account_id == Account.id)
        .where(AccountLink.provider == DISCORD, AccountLink.external_id == discord_id)
    )
    if account is not None:
        return account, False
    account = (await session.execute(insert(Account).values().returning(Account))).scalar_one()
    session.add(AccountLink(account_id=account.id, provider=DISCORD, external_id=discord_id))
    await session.flush()
    await publish(
        session,
        "account.created",
        {"account_id": str(account.id), "provider": DISCORD, "external_id": str(discord_id)},
        aggregate_type="account",
        aggregate_id=account.id,
        actor=actor_label,
    )
    return account, True


async def ensure_discord_account(
    session: AsyncSession, actor: Actor, discord_id: int, admin_ids: Collection[int]
) -> AccountView:
    """Look up (or create) the account of a Discord user, e.g. before giving them a role
    from the bot. Needs a permission that manages people."""
    if not (
        actor.can(Permission.USERS_READ)
        or actor.can(Permission.ROLES_MANAGE)
        or actor.can(Permission.PERMISSIONS_MANAGE_OTHERS)
    ):
        actor.require(Permission.USERS_READ)
    account, _ = await provision_discord(session, discord_id, actor_label=actor.label)
    return await account_view(session, account, admin_ids)


async def get_account(
    session: AsyncSession, actor: Actor, account_id: int, admin_ids: Collection[int]
) -> AccountView:
    """``users:read``, or the account itself."""
    if actor.account_id != account_id:
        actor.require(Permission.USERS_READ)
    return await account_view(session, await _account(session, account_id), admin_ids)


async def me(session: AsyncSession, actor: Actor, admin_ids: Collection[int]) -> AccountView:
    if actor.kind is not ActorKind.ACCOUNT or actor.account_id is None:
        raise PermissionDenied("An account is required (X-Acting-Discord-Id)")
    return await account_view(session, await _account(session, actor.account_id), admin_ids)


async def list_accounts(
    session: AsyncSession,
    actor: Actor,
    admin_ids: Collection[int],
    *,
    role_id: int | None = None,
    limit: int = 100,
    after_id: int | None = None,
) -> list[AccountView]:
    actor.require(Permission.USERS_READ)
    stmt = select(Account).order_by(Account.id).limit(max(1, min(limit, 200)))
    if after_id is not None:
        stmt = stmt.where(Account.id > after_id)
    if role_id is not None:
        stmt = stmt.join(AccountRole, AccountRole.account_id == Account.id).where(
            AccountRole.role_id == role_id
        )
    return [await account_view(session, a, admin_ids) for a in (await session.scalars(stmt))]


async def _target_rank(
    session: AsyncSession, actor: Actor, account: Account, admin_ids: Collection[int]
) -> AccountView:
    """Hierarchy check against another account (skipped for oneself)."""
    view = await account_view(session, account, admin_ids)
    if actor.account_id != account.id:
        check_rank(actor.rank, view.rank, bypass=_bypass(actor), target_is_owner=view.is_owner)
    elif view.is_owner and not actor.is_owner:
        raise PermissionDenied("Owners cannot be modified", code=ec.ACC_OWNER_PROTECTED)
    return view


async def set_account_roles(
    session: AsyncSession,
    actor: Actor,
    account_id: int,
    *,
    add: Iterable[int] = (),
    remove: Iterable[int] = (),
    admin_ids: Collection[int],
) -> AccountView:
    """Assign or withdraw custom roles (``roles:manage``; on oneself also
    ``permissions:manage_self``)."""
    actor.require(Permission.ROLES_MANAGE)
    if actor.account_id == account_id:
        actor.require(Permission.PERMISSIONS_MANAGE_SELF)
    add_ids, remove_ids = set(add), set(remove)
    if add_ids & remove_ids:
        raise InvalidInput("A role cannot be added and removed at once")
    account = await _account(session, account_id, lock=True)
    await _target_rank(session, actor, account, admin_ids)
    current = set(
        (
            await session.scalars(
                select(AccountRole.role_id).where(AccountRole.account_id == account_id)
            )
        ).all()
    )
    add_ids -= current
    remove_ids &= current
    for role in await _roles(session, add_ids | remove_ids):
        if role.kind != RoleKind.CUSTOM.value:
            raise Conflict("The base and Visitors roles are implicit", code=ec.ACC_ROLE_PROTECTED)
        check_rank(actor.rank, role.position, bypass=_bypass(actor), target_is_owner=False)
        check_escalation(
            _actor_holds(actor), parse_grantable(role.permissions), is_owner=actor.is_owner
        )
    if add_ids:
        session.add_all(AccountRole(account_id=account_id, role_id=r) for r in sorted(add_ids))
    if remove_ids:
        await session.execute(
            delete(AccountRole).where(
                AccountRole.account_id == account_id, AccountRole.role_id.in_(remove_ids)
            )
        )
    await session.flush()
    if add_ids or remove_ids:
        await publish(
            session,
            "account.roles_changed",
            {
                "account_id": str(account_id),
                "added": [str(r) for r in sorted(add_ids)],
                "removed": [str(r) for r in sorted(remove_ids)],
            },
            aggregate_type="account",
            aggregate_id=account_id,
            actor=actor.label,
        )
    return await account_view(session, account, admin_ids)


async def set_account_permissions(
    session: AsyncSession,
    actor: Actor,
    account_id: int,
    changes: Mapping[str, str | None],
    admin_ids: Collection[int],
) -> AccountView:
    """Set personal permissions: ``allow``, ``deny`` or ``None`` (inherited)."""
    is_self = actor.account_id == account_id
    actor.require(
        Permission.PERMISSIONS_MANAGE_SELF if is_self else Permission.PERMISSIONS_MANAGE_OTHERS
    )
    wanted: dict[Permission, str | None] = {}
    for name, state in changes.items():
        (permission,) = parse_grantable([name])
        if state is not None and state not in PermissionState:
            raise InvalidInput(
                "State must be allow, deny or null (inherited)",
                code=ec.STF_BAD_PERMISSION,
                state=str(state)[:16],
            )
        wanted[permission] = state
    account = await _account(session, account_id, lock=True)
    await _target_rank(session, actor, account, admin_ids)
    current = dict(
        (
            await session.execute(
                select(AccountPermission.permission, AccountPermission.state).where(
                    AccountPermission.account_id == account_id
                )
            )
        ).all()
    )
    diff = {p: s for p, s in wanted.items() if current.get(p.value) != s}
    check_escalation(_actor_holds(actor), diff, is_owner=actor.is_owner)
    for permission, state in diff.items():
        if state is None:
            await session.execute(
                delete(AccountPermission).where(
                    AccountPermission.account_id == account_id,
                    AccountPermission.permission == permission.value,
                )
            )
        else:
            stmt = insert(AccountPermission).values(
                account_id=account_id, permission=permission.value, state=state
            )
            await session.execute(
                stmt.on_conflict_do_update(
                    index_elements=[AccountPermission.account_id, AccountPermission.permission],
                    set_={"state": state, "updated_at": func.now()},
                )
            )
    if diff:
        await publish(
            session,
            "account.permissions_changed",
            {
                "account_id": str(account_id),
                "changes": {
                    p.value: {"before": current.get(p.value), "after": s}
                    for p, s in sorted(diff.items())
                },
            },
            aggregate_type="account",
            aggregate_id=account_id,
            actor=actor.label,
        )
    return await account_view(session, account, admin_ids)


# --- Roles --------------------------------------------------------------------------
async def _roles(session: AsyncSession, ids: Iterable[int]) -> list[Role]:
    ids = set(ids)
    if not ids:
        return []
    rows = list((await session.scalars(select(Role).where(Role.id.in_(ids)))).all())
    missing = ids - {r.id for r in rows}
    if missing:
        raise NotFound("Role not found", code=ec.ACC_ROLE_NOT_FOUND, role_id=str(min(missing)))
    return rows


async def _role(session: AsyncSession, role_id: int, *, lock: bool = False) -> Role:
    stmt = select(Role).where(Role.id == role_id)
    if lock:
        stmt = stmt.with_for_update()
    role = await session.scalar(stmt)
    if role is None:
        raise NotFound("Role not found", code=ec.ACC_ROLE_NOT_FOUND, role_id=str(role_id))
    return role


def _clean_name(value: str) -> str:
    name = " ".join(value.split())
    if not 1 <= len(name) <= _MAX_NAME:
        raise InvalidInput("Role name must be 1 to 100 characters", max_chars=_MAX_NAME)
    return name


async def _name_free(session: AsyncSession, name: str, role_id: int | None = None) -> None:
    stmt = select(Role.id).where(func.lower(Role.name) == name.lower())
    if role_id is not None:
        stmt = stmt.where(Role.id != role_id)
    if await session.scalar(stmt) is not None:
        raise Conflict("A role with this name already exists", code=ec.ACC_ROLE_NAME_TAKEN)


def _allowed_for(kind: str) -> frozenset[Permission]:
    return VISITOR_ALLOWED if kind == RoleKind.VISITORS.value else GRANTABLE_PERMISSIONS


async def _lock_positions(session: AsyncSession) -> int:
    """Serialise reorderings; return the highest custom position."""
    await session.execute(select(func.pg_advisory_xact_lock(func.hashtext("roles:positions"))))
    top = await session.scalar(
        select(func.max(Role.position)).where(Role.kind == RoleKind.CUSTOM.value)
    )
    return int(top or 0)


def _check_position(actor: Actor, position: int) -> None:
    if position < 1:
        raise InvalidInput("Custom role positions start at 1")
    check_rank(actor.rank, position, bypass=_bypass(actor), target_is_owner=False)


async def list_roles(session: AsyncSession, actor: Actor) -> list[RoleView]:
    """All roles, highest first, with their member counts."""
    if not actor.can(Permission.ROLES_MANAGE):
        actor.require(Permission.USERS_READ)
    counts = dict(
        (
            await session.execute(
                select(AccountRole.role_id, func.count()).group_by(AccountRole.role_id)
            )
        ).all()
    )
    roles = (await session.scalars(select(Role).order_by(Role.position.desc(), Role.id))).all()
    return [_role_view(r, int(counts.get(r.id, 0))) for r in roles]


async def create_role(
    session: AsyncSession,
    actor: Actor,
    *,
    name: str,
    permissions: Iterable[str] = (),
    public: bool = False,
    position: int | None = None,
) -> RoleView:
    actor.require(Permission.ROLES_MANAGE)
    clean = _clean_name(name)
    perms = parse_grantable(permissions)
    check_escalation(_actor_holds(actor), perms, is_owner=actor.is_owner)
    await _name_free(session, clean)
    top = await _lock_positions(session)
    position = 1 if position is None else min(position, top + 1)
    _check_position(actor, position)
    await session.execute(
        update(Role)
        .where(Role.kind == RoleKind.CUSTOM.value, Role.position >= position)
        .values(position=Role.position + 1)
    )
    role = Role(
        name=clean,
        kind=RoleKind.CUSTOM.value,
        position=position,
        permissions=list(_values(perms)),
        public=public,
    )
    session.add(role)
    await session.flush()
    await session.refresh(role)
    await publish(
        session,
        "role.created",
        {
            "role_id": str(role.id),
            "name": role.name,
            "position": role.position,
            "public": role.public,
            "permissions": list(_values(perms)),
        },
        aggregate_type="role",
        aggregate_id=role.id,
        actor=actor.label,
    )
    return _role_view(role)


async def update_role(
    session: AsyncSession,
    actor: Actor,
    role_id: int,
    *,
    name: str | None = None,
    permissions: Iterable[str] | None = None,
    public: bool | None = None,
    position: int | None = None,
) -> RoleView:
    actor.require(Permission.ROLES_MANAGE)
    role = await _role(session, role_id, lock=True)
    check_rank(actor.rank, role.position, bypass=_bypass(actor), target_is_owner=False)
    special = role.kind != RoleKind.CUSTOM.value
    changes: dict[str, dict[str, object]] = {}
    if name is not None:
        clean = _clean_name(name)
        if clean != role.name:
            await _name_free(session, clean, role.id)
            changes["name"] = {"before": role.name, "after": clean}
            role.name = clean
    if permissions is not None:
        new = parse_grantable(permissions, allowed=_allowed_for(role.kind))
        old = parse_grantable(role.permissions, allowed=GRANTABLE_PERMISSIONS)
        check_escalation(_actor_holds(actor), new ^ old, is_owner=actor.is_owner)
        if new != old:
            changes["permissions"] = {
                "added": list(_values(new - old)),
                "removed": list(_values(old - new)),
            }
            role.permissions = list(_values(new))
    if public is not None and public != role.public:
        if special:
            raise Conflict(
                "The base and Visitors roles are not displayed", code=ec.ACC_ROLE_PROTECTED
            )
        changes["public"] = {"before": role.public, "after": public}
        role.public = public
    if position is not None and position != role.position:
        if special:
            raise Conflict(
                "The base and Visitors roles cannot be moved", code=ec.ACC_ROLE_PROTECTED
            )
        top = await _lock_positions(session)
        position = min(position, top)
        _check_position(actor, position)
        old_position = role.position
        if position > old_position:
            shift = (
                update(Role)
                .where(
                    Role.kind == RoleKind.CUSTOM.value,
                    Role.position > old_position,
                    Role.position <= position,
                )
                .values(position=Role.position - 1)
            )
        else:
            shift = (
                update(Role)
                .where(
                    Role.kind == RoleKind.CUSTOM.value,
                    Role.position >= position,
                    Role.position < old_position,
                )
                .values(position=Role.position + 1)
            )
        await session.execute(shift)
        role.position = position
        changes["position"] = {"before": old_position, "after": position}
    if changes:
        role.updated_at = func.now()
        await session.flush()
        await session.refresh(role)
        await publish(
            session,
            "role.updated",
            {"role_id": str(role.id), "name": role.name, "changes": changes},
            aggregate_type="role",
            aggregate_id=role.id,
            actor=actor.label,
        )
    return _role_view(role)


async def delete_role(session: AsyncSession, actor: Actor, role_id: int) -> None:
    actor.require(Permission.ROLES_MANAGE)
    role = await _role(session, role_id, lock=True)
    if role.kind != RoleKind.CUSTOM.value:
        raise Conflict("The base and Visitors roles cannot be deleted", code=ec.ACC_ROLE_PROTECTED)
    check_rank(actor.rank, role.position, bypass=_bypass(actor), target_is_owner=False)
    perms = parse_grantable(role.permissions)
    check_escalation(_actor_holds(actor), perms, is_owner=actor.is_owner)
    await _lock_positions(session)
    members = await session.scalar(
        select(func.count()).select_from(AccountRole).where(AccountRole.role_id == role.id)
    )
    position = role.position
    await session.delete(role)
    await session.execute(
        update(Role)
        .where(Role.kind == RoleKind.CUSTOM.value, Role.position > position)
        .values(position=Role.position - 1)
    )
    await session.flush()
    await publish(
        session,
        "role.deleted",
        {
            "role_id": str(role_id),
            "name": role.name,
            "permissions": list(_values(perms)),
            "members": int(members or 0),
        },
        aggregate_type="role",
        aggregate_id=role_id,
        actor=actor.label,
    )


async def seed_default_roles(session: AsyncSession) -> None:
    """Create the default roles that are missing (tests, empty databases); the migration
    seeds them in production. Existing roles are never modified."""
    for default in DEFAULT_ROLES:
        exists = await session.scalar(
            select(Role.id).where(func.lower(Role.name) == default.name.lower())
        )
        if exists is None:
            session.add(
                Role(
                    name=default.name,
                    kind=default.kind.value,
                    position=default.position,
                    permissions=list(_values(default.permissions)),
                    public=default.public,
                )
            )
    await session.flush()


# --- Account status (restriction, ban) ------------------------------------------------


async def set_account_status(
    session: AsyncSession,
    actor: Actor,
    account_id: int,
    status: str,
    *,
    reason: str,
    admin_ids: Collection[int],
    confirm: Callable[[str, str], Awaitable[None]] | None = None,
    until: datetime | None = None,
) -> AccountView:
    """Restrict (``users:restrict``, writing suspended until ``until`` or until lifted),
    ban or unban (``users:ban``) an account. A ban is reconfirmed with a security key
    bound to this target (``confirm``)."""
    if status not in {s.value for s in AccountStatus}:
        raise InvalidInput("Unknown account status", status=status[:20])
    if until is not None:
        now = datetime.now(UTC)
        if status != AccountStatus.RESTRICTED.value or until.tzinfo is None:
            raise InvalidInput("An end date only applies to a restriction", field="until")
        if not now < until <= now + MAX_RESTRICTION:
            raise InvalidInput("A restriction ends within a year", field="until")
    account = await _account(session, account_id, lock=True)
    needs_ban = AccountStatus.BANNED.value in (status, account.status)
    actor.require(Permission.USERS_BAN if needs_ban else Permission.USERS_RESTRICT)
    if actor.account_id == account_id:
        raise PermissionDenied("You cannot change your own status", code=ec.ACC_HIERARCHY)
    await _target_rank(session, actor, account, admin_ids)
    if status == AccountStatus.BANNED.value:
        if confirm is None:
            raise PermissionDenied(
                "A ban must be confirmed with a security key",
                code=ec.AUTH_CONFIRMATION_REQUIRED,
            )
        await confirm("users:ban", str(account_id))
    previous = account.status
    restricted_until = until if status == AccountStatus.RESTRICTED.value else None
    if previous == status and account.restricted_until == restricted_until:
        return await account_view(session, account, admin_ids)
    account.status = status
    account.restricted_until = restricted_until
    account.updated_at = func.now()
    await session.flush()
    if status == AccountStatus.BANNED.value:
        # A ban ends every session at once.
        from tower.core.models.login import AuthSession

        await session.execute(
            update(AuthSession)
            .where(AuthSession.account_id == account_id, AuthSession.revoked_at.is_(None))
            .values(revoked_at=func.now())
        )
    await publish(
        session,
        "account.status_changed",
        {
            "account_id": str(account_id),
            "from": previous,
            "to": status,
            "until": None if restricted_until is None else restricted_until.isoformat(),
            "reason": reason[:500],
        },
        aggregate_type="account",
        aggregate_id=account_id,
        actor=actor.label,
    )
    await session.refresh(account)
    return await account_view(session, account, admin_ids)
