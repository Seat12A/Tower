"""Reading the action log (``audit:read``, or one's own entries) and logging denied
attempts. Entries of actions are written by ``events.audit.record`` (via ``publish``)."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tower.core.domain import error_codes as ec
from tower.core.domain.errors import InvalidInput
from tower.core.domain.security import Actor, Permission
from tower.core.events import audit
from tower.core.models.auth import AuditEntry


@dataclass(frozen=True, slots=True)
class AuditFilter:
    account_id: int | None = None
    action: str | None = None
    target_type: str | None = None
    target_id: str | None = None
    outcome: str | None = None
    before: int | None = None
    limit: int = 50


async def list_entries(session: AsyncSession, actor: Actor, flt: AuditFilter) -> list[AuditEntry]:
    """Newest first. Without ``audit:read``, an account reads only its own entries."""
    own = actor.account_id is not None and flt.account_id == actor.account_id
    if not own:
        actor.require(Permission.AUDIT_READ)
    if flt.outcome not in (None, "done", "denied"):
        raise InvalidInput("Unknown outcome", code=ec.ACC_BAD_AUDIT_FILTER)
    stmt = select(AuditEntry).order_by(AuditEntry.id.desc()).limit(max(1, min(flt.limit, 200)))
    if flt.account_id is not None:
        stmt = stmt.where(AuditEntry.account_id == flt.account_id)
    if flt.action:
        stmt = stmt.where(AuditEntry.action == flt.action)
    if flt.target_type:
        stmt = stmt.where(AuditEntry.target_type == flt.target_type)
    if flt.target_id:
        stmt = stmt.where(AuditEntry.target_id == flt.target_id)
    if flt.outcome:
        stmt = stmt.where(AuditEntry.outcome == flt.outcome)
    if flt.before is not None:
        stmt = stmt.where(AuditEntry.id < flt.before)
    return list((await session.scalars(stmt)).all())


async def record_denied(
    session: AsyncSession,
    actor: Actor,
    *,
    action: str,
    code: str,
    permission: str | None = None,
) -> None:
    """A refused attempt (missing permission, hierarchy, escalation): often the first
    sign of an attack. ``action`` is the route (``PATCH /v1/roles/{role_id}``)."""
    data: dict[str, object] = {"code": code}
    if permission:
        data["permission"] = permission
    await audit.record(session, action[:128], actor=actor.label, data=data, outcome="denied")
