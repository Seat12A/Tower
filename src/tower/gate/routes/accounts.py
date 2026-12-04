"""Accounts, roles, personal permissions and the action log."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, BackgroundTasks, Path, Query, Request, Response
from pydantic import ConfigDict, Field

from tower.core.usecases import accounts as uc
from tower.core.usecases import audit_log
from tower.gate.api_model import ApiModel
from tower.gate.deps import ActorDep, ReadSession, WriteSession

router = APIRouter(tags=["accounts"])

AccountId = Annotated[int, Path(ge=1, description="Account id")]
RoleId = Annotated[int, Path(ge=1, description="Role id")]
DiscordId = Annotated[int, Path(ge=1, description="Discord id")]


class RoleOut(ApiModel):
    id: str
    name: str
    kind: str
    """``base`` (every signed-in account), ``visitors`` (not signed in) or ``custom``."""
    position: int
    """Higher ranks higher; the base and Visitors roles sit at 0."""
    public: bool
    permissions: list[str]
    members: int

    @classmethod
    def of(cls, r: uc.RoleView) -> RoleOut:
        return cls(
            id=str(r.id),
            name=r.name,
            kind=r.kind,
            position=r.position,
            public=r.public,
            permissions=list(r.permissions),
            members=r.members,
        )


class AccountOut(ApiModel):
    id: str
    display_name: str | None
    status: str
    discord_id: str | None
    is_owner: bool
    rank: int
    roles: list[RoleOut]
    allowed: list[str]
    """Personal permissions in the ``allow`` state."""
    denied: list[str]
    """Personal permissions in the ``deny`` state (win over every role)."""
    effective_permissions: list[str]
    restricted_until: datetime | None
    """End of a temporary restriction (``null``: until lifted)."""
    created_at: datetime

    @classmethod
    def of(cls, a: uc.AccountView) -> AccountOut:
        return cls(
            id=str(a.id),
            display_name=a.display_name,
            status=a.status,
            discord_id=None if a.discord_id is None else str(a.discord_id),
            is_owner=a.is_owner,
            rank=a.rank,
            roles=[RoleOut.of(r) for r in a.roles],
            allowed=list(a.allowed),
            denied=list(a.denied),
            effective_permissions=list(a.effective),
            restricted_until=a.restricted_until,
            created_at=a.created_at,
        )


class MeOut(AccountOut):
    actor_permissions: list[str]
    """Permissions through this client (already ∩ the service token's scopes)."""


class AccountList(ApiModel):
    items: list[AccountOut]


class RoleList(ApiModel):
    items: list[RoleOut]


class RoleCreate(ApiModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=100)
    permissions: list[str] = Field(default_factory=list, max_length=64)
    public: bool = False
    position: int | None = Field(default=None, ge=1)


class RoleUpdate(ApiModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, min_length=1, max_length=100)
    permissions: list[str] | None = Field(default=None, max_length=64)
    public: bool | None = None
    position: int | None = Field(default=None, ge=1)


class RolesChange(ApiModel):
    model_config = ConfigDict(extra="forbid")
    add: list[str] = Field(default_factory=list, max_length=32)
    remove: list[str] = Field(default_factory=list, max_length=32)


class PermissionsChange(ApiModel):
    model_config = ConfigDict(extra="forbid")
    changes: dict[str, Literal["allow", "deny"] | None] = Field(max_length=64)
    """Permission -> ``allow``, ``deny`` or ``null`` (back to inherited)."""


class AuditOut(ApiModel):
    id: str
    created_at: datetime
    actor: str
    account_id: str | None
    channel: str | None
    action: str
    outcome: str
    target_type: str | None
    target_id: str | None
    data: dict[str, object]
    reason: str | None
    request_id: str | None
    critical: bool


class AuditPage(ApiModel):
    items: list[AuditOut]
    next_before: str | None
    """Pass as ``before`` to read older entries."""


def _admin_ids(request: Request) -> frozenset[int]:
    return frozenset(request.app.state.settings.admin_discord_ids)


def _forget(request: Request, background: BackgroundTasks) -> None:
    """Drop cached actors now and once the transaction has committed (background tasks
    run after the session dependency exits), so no request re-caches old rights."""
    resolver = request.app.state.resolver
    resolver.forget_all()
    background.add_task(resolver.forget_all)


def _ids(values: list[str]) -> list[int]:
    out = []
    for v in values:
        if not v.isdigit():
            from tower.core.domain.errors import InvalidInput

            raise InvalidInput("Role ids are numeric strings", role_id=v[:32])
        out.append(int(v))
    return out


# --- Accounts -----------------------------------------------------------------------
@router.get("/v1/me", response_model=MeOut)
async def get_me(request: Request, actor: ActorDep, session: ReadSession) -> MeOut:
    view = await uc.me(session, actor, _admin_ids(request))
    return MeOut(
        **AccountOut.of(view).model_dump(),
        actor_permissions=sorted(p.value for p in actor.permissions),
    )


@router.get("/v1/accounts", response_model=AccountList)
async def list_accounts(
    request: Request,
    actor: ActorDep,
    session: ReadSession,
    role_id: Annotated[int | None, Query(ge=1)] = None,
    after: Annotated[int | None, Query(ge=0)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
) -> AccountList:
    items = await uc.list_accounts(
        session, actor, _admin_ids(request), role_id=role_id, after_id=after, limit=limit
    )
    return AccountList(items=[AccountOut.of(a) for a in items])


@router.get("/v1/accounts/{account_id}", response_model=AccountOut)
async def get_account(
    request: Request, account_id: AccountId, actor: ActorDep, session: ReadSession
) -> AccountOut:
    return AccountOut.of(await uc.get_account(session, actor, account_id, _admin_ids(request)))


@router.put("/v1/accounts/discord/{discord_id}", response_model=AccountOut)
async def ensure_discord_account(
    request: Request, discord_id: DiscordId, actor: ActorDep, session: WriteSession
) -> AccountOut:
    """Account of a Discord user, created if needed (the bot, before giving a role)."""
    view = await uc.ensure_discord_account(session, actor, discord_id, _admin_ids(request))
    return AccountOut.of(view)


@router.patch("/v1/accounts/{account_id}/roles", response_model=AccountOut)
async def change_account_roles(
    request: Request,
    background: BackgroundTasks,
    account_id: AccountId,
    body: RolesChange,
    actor: ActorDep,
    session: WriteSession,
) -> AccountOut:
    view = await uc.set_account_roles(
        session,
        actor,
        account_id,
        add=_ids(body.add),
        remove=_ids(body.remove),
        admin_ids=_admin_ids(request),
    )
    _forget(request, background)
    return AccountOut.of(view)


@router.patch("/v1/accounts/{account_id}/permissions", response_model=AccountOut)
async def change_account_permissions(
    request: Request,
    background: BackgroundTasks,
    account_id: AccountId,
    body: PermissionsChange,
    actor: ActorDep,
    session: WriteSession,
) -> AccountOut:
    view = await uc.set_account_permissions(
        session, actor, account_id, body.changes, _admin_ids(request)
    )
    _forget(request, background)
    return AccountOut.of(view)


# --- Roles --------------------------------------------------------------------------
@router.get("/v1/roles", response_model=RoleList)
async def list_roles(actor: ActorDep, session: ReadSession) -> RoleList:
    return RoleList(items=[RoleOut.of(r) for r in await uc.list_roles(session, actor)])


@router.post("/v1/roles", response_model=RoleOut, status_code=201)
async def create_role(
    request: Request,
    background: BackgroundTasks,
    body: RoleCreate,
    actor: ActorDep,
    session: WriteSession,
) -> RoleOut:
    role = await uc.create_role(
        session,
        actor,
        name=body.name,
        permissions=body.permissions,
        public=body.public,
        position=body.position,
    )
    _forget(request, background)
    return RoleOut.of(role)


@router.patch("/v1/roles/{role_id}", response_model=RoleOut)
async def update_role(
    request: Request,
    background: BackgroundTasks,
    role_id: RoleId,
    body: RoleUpdate,
    actor: ActorDep,
    session: WriteSession,
) -> RoleOut:
    role = await uc.update_role(
        session,
        actor,
        role_id,
        name=body.name,
        permissions=body.permissions,
        public=body.public,
        position=body.position,
    )
    _forget(request, background)
    return RoleOut.of(role)


@router.delete("/v1/roles/{role_id}", status_code=204)
async def delete_role(
    request: Request,
    background: BackgroundTasks,
    role_id: RoleId,
    actor: ActorDep,
    session: WriteSession,
) -> Response:
    await uc.delete_role(session, actor, role_id)
    _forget(request, background)
    return Response(status_code=204)


# --- Audit log ----------------------------------------------------------------------
@router.get("/v1/audit", response_model=AuditPage)
async def list_audit(
    actor: ActorDep,
    session: ReadSession,
    account_id: Annotated[int | None, Query(ge=1)] = None,
    action: Annotated[str | None, Query(max_length=64)] = None,
    target_type: Annotated[str | None, Query(max_length=64)] = None,
    target_id: Annotated[str | None, Query(max_length=128)] = None,
    outcome: Annotated[Literal["done", "denied"] | None, Query()] = None,
    before: Annotated[int | None, Query(ge=1)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> AuditPage:
    """``audit:read``; without it, only one's own actions (``account_id`` = oneself)."""
    rows = await audit_log.list_entries(
        session,
        actor,
        audit_log.AuditFilter(
            account_id=account_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            outcome=outcome,
            before=before,
            limit=limit,
        ),
    )
    items = [
        AuditOut(
            id=str(r.id),
            created_at=r.created_at,
            actor=r.actor,
            account_id=None if r.account_id is None else str(r.account_id),
            channel=r.channel,
            action=r.action,
            outcome=r.outcome,
            target_type=r.target_type,
            target_id=r.target_id,
            data=r.data,
            reason=r.reason,
            request_id=r.request_id,
            critical=r.critical,
        )
        for r in rows
    ]
    return AuditPage(items=items, next_before=items[-1].id if len(items) == limit else None)


class Confirmation(ApiModel):
    handle: str
    credential: dict[str, Any]


class StatusChange(ApiModel):
    status: Literal["active", "restricted", "banned"]
    reason: str = Field(min_length=1, max_length=500)
    until: datetime | None = None
    """End of a restriction (timezone-aware, at most one year); only with ``restricted``."""
    confirmation: Confirmation | None = None
    """Security-key confirmation (``POST /v1/auth/confirmations``), required to ban."""


@router.post("/v1/accounts/{account_id}/status", response_model=AccountOut)
async def change_account_status(
    request: Request,
    background: BackgroundTasks,
    account_id: AccountId,
    body: StatusChange,
    actor: ActorDep,
    session: WriteSession,
) -> AccountOut:
    """Restrict (``users:restrict``), ban or unban (``users:ban``, secure session, key
    confirmation for a ban)."""
    from tower.core.usecases import factors
    from tower.gate.routes.auth import _cfg, _settings

    confirm = None
    if body.confirmation is not None:
        given = body.confirmation

        async def confirm(action: str, target: str) -> None:
            await factors.confirm_action(
                session,
                actor,
                _cfg(_settings(request)),
                given.handle,
                given.credential,
                action,
                target,
            )

    view = await uc.set_account_status(
        session,
        actor,
        account_id,
        body.status,
        reason=body.reason,
        admin_ids=_admin_ids(request),
        confirm=confirm,
        until=body.until,
    )
    _forget(request, background)
    return AccountOut.of(view)
