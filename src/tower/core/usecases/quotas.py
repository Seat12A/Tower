"""Common per-account daily quotas (see ``docs/quotas.md``).

``consume`` is the single entry point an endpoint calls before doing a metered action.
The counter lives in ``quota_counters`` and is incremented atomically (one statement), so
concurrent requests can never exceed the limit.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import delete, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from tower.core.domain import error_codes as ec
from tower.core.domain.errors import NotFound, PermissionDenied, QuotaExceeded, Unauthenticated
from tower.core.domain.methodology import ContributionStatus
from tower.core.domain.quotas import (
    DEFAULT_LIMITS,
    INTERNAL_QUOTAS,
    Quota,
    effective_limit,
    tier_factor,
    validate_limits,
)
from tower.core.domain.security import Actor, ActorKind, Permission, RoleKind, check_rank
from tower.core.events.outbox import publish
from tower.core.models.auth import Account, AccountLink, AccountRole, Role
from tower.core.models.cases import CaseEvidence, CaseNoteProposal
from tower.core.models.login import QuotaCounter

UNLIMITED = -1
"""Returned by ``consume`` for actors that are not limited (owners, system, non-accounts)."""

_CONSUME = text(
    """
    INSERT INTO quota_counters (subject, quota, day, used)
    SELECT CAST(:subject AS text), CAST(:quota AS text), CAST(:day AS date),
           CAST(:amount AS integer)
    WHERE CAST(:amount AS integer) <= CAST(:limit AS integer)
    ON CONFLICT (subject, quota, day) DO UPDATE
        SET used = quota_counters.used + CAST(:amount AS integer)
        WHERE quota_counters.used + CAST(:amount AS integer) <= CAST(:limit AS integer)
    RETURNING used
    """
)


@dataclass(frozen=True, slots=True)
class QuotaUsage:
    quota: str
    limit: int
    used: int
    remaining: int
    resets_at: datetime


def _now(now: datetime | None) -> datetime:
    return (now or datetime.now(UTC)).astimezone(UTC)


def _resets_at(now: datetime) -> datetime:
    return datetime.combine(now.date() + timedelta(days=1), datetime.min.time(), tzinfo=UTC)


def subject_of(account_id: int) -> str:
    return f"account:{account_id}"


async def _limits(session: AsyncSession, account_id: int, now: datetime) -> dict[Quota, int]:
    """Effective daily limit of every quota for an account."""
    created = await session.scalar(select(Account.created_at).where(Account.id == account_id))
    if created is None:
        raise NotFound("Account not found", code=ec.ACC_NOT_FOUND, account_id=str(account_id))
    if created.tzinfo is None:
        created = created.replace(tzinfo=UTC)
    linked = await session.scalar(
        select(AccountLink.id).where(AccountLink.account_id == account_id).limit(1)
    )
    role_quotas = (
        await session.scalars(
            select(Role.quotas)
            .outerjoin(
                AccountRole,
                (AccountRole.role_id == Role.id) & (AccountRole.account_id == account_id),
            )
            .where((Role.kind == RoleKind.BASE.value) | (AccountRole.account_id == account_id))
        )
    ).all()
    accepted = await session.scalar(
        select(
            select(func.count())
            .select_from(CaseEvidence)
            .where(
                CaseEvidence.contributor_account_id == account_id,
                CaseEvidence.status == ContributionStatus.ACCEPTED.value,
            )
            .scalar_subquery()
            + select(func.count())
            .select_from(CaseNoteProposal)
            .where(
                CaseNoteProposal.contributor_account_id == account_id,
                CaseNoteProposal.status == ContributionStatus.ACCEPTED.value,
            )
            .scalar_subquery()
        )
    )
    factor = tier_factor(
        (now - created).total_seconds() / 86400,
        strong_link=linked is not None,
        accepted_contributions=int(accepted or 0),
    )
    return {
        q: effective_limit(
            [rq.get(q.value) if isinstance(rq.get(q.value), int) else None for rq in role_quotas],
            DEFAULT_LIMITS[q],
            factor,
        )
        for q in Quota
        if q not in INTERNAL_QUOTAS
    }


async def _increment(
    session: AsyncSession, subject: str, quota: Quota, limit: int, amount: int, now: datetime
) -> int:
    used = await session.scalar(
        _CONSUME,
        {
            "subject": subject,
            "quota": quota.value,
            "day": now.date(),
            "amount": amount,
            "limit": limit,
        },
    )
    if used is None:
        raise QuotaExceeded(
            "Daily quota reached",
            quota=quota.value,
            limit=limit,
            resets_at=_resets_at(now).isoformat(),
        )
    return int(used)


async def consume(
    session: AsyncSession,
    actor: Actor,
    quota: Quota,
    amount: int = 1,
    *,
    now: datetime | None = None,
) -> int:
    """Spend ``amount`` of a daily quota and return what remains.

    Owners, the system actor and non-account actors are not limited (``UNLIMITED``).
    Raises ``QuotaExceeded`` (HTTP 429, ``TWR-QTA-001``) when the limit would be passed.
    """
    account_id = actor.account_id
    if actor.is_owner or actor.kind is ActorKind.SYSTEM or account_id is None:
        return UNLIMITED
    moment = _now(now)
    limit = (await _limits(session, account_id, moment))[quota]
    used = await _increment(session, subject_of(account_id), quota, limit, amount, moment)
    return limit - used


async def consume_subject(
    session: AsyncSession,
    subject: str,
    quota: Quota,
    limit: int,
    amount: int = 1,
    *,
    now: datetime | None = None,
) -> int:
    """Same atomic logic for a non-account subject (e.g. ``ip:<keyed hash>``)."""
    moment = _now(now)
    used = await _increment(session, subject, quota, limit, amount, moment)
    return limit - used


async def usage(
    session: AsyncSession, actor: Actor, *, now: datetime | None = None
) -> list[QuotaUsage]:
    """Limits and consumption of the day for the actor's own account."""
    account_id = actor.account_id
    if account_id is None:
        if actor.kind is ActorKind.ANONYMOUS:
            raise Unauthenticated("Sign in to see your quotas")
        raise PermissionDenied("An account is required")
    moment = _now(now)
    limits = await _limits(session, account_id, moment)
    rows = await session.execute(
        select(QuotaCounter.quota, QuotaCounter.used).where(
            QuotaCounter.subject == subject_of(account_id), QuotaCounter.day == moment.date()
        )
    )
    used = {quota: n for quota, n in rows.all()}
    reset = _resets_at(moment)
    return [
        QuotaUsage(
            q.value,
            limits[q],
            used.get(q.value, 0),
            max(0, limits[q] - used.get(q.value, 0)),
            reset,
        )
        for q in Quota
        if q not in INTERNAL_QUOTAS
    ]


async def set_role_quotas(
    session: AsyncSession, actor: Actor, role_id: int, limits: Mapping[str, object]
) -> dict[str, int]:
    """Replace the daily limits of a role (same hierarchy rule as ``update_role``)."""
    actor.require(Permission.QUOTAS_MANAGE)
    clean = validate_limits(limits)
    role = await session.scalar(select(Role).where(Role.id == role_id).with_for_update())
    if role is None:
        raise NotFound("Role not found", code=ec.ACC_ROLE_NOT_FOUND, role_id=str(role_id))
    bypass = actor.is_owner or actor.can(Permission.HIERARCHY_BYPASS)
    check_rank(actor.rank, role.position, bypass=bypass, target_is_owner=False)
    before = dict(role.quotas)
    role.quotas = dict(clean)
    await session.flush()
    await publish(
        session,
        "role.quotas_updated",
        {"role_id": str(role.id), "name": role.name, "before": before, "after": clean},
        aggregate_type="role",
        aggregate_id=role.id,
        actor=actor.label,
    )
    return clean


async def purge_counters(
    session: AsyncSession, *, keep_days: int = 7, now: datetime | None = None
) -> int:
    """Delete counters older than ``keep_days`` days."""
    cutoff: date = _now(now).date() - timedelta(days=keep_days)
    result = await session.execute(delete(QuotaCounter).where(QuotaCounter.day < cutoff))
    return int(result.rowcount)  # type: ignore[attr-defined]
