"""The single queue of requested cases (docs/cases.md, « File unique »).

Ordered by a public score blind to the author (requests, reach, risk, age) plus the
manual adjustment of ``queue:manage`` (always with a journaled reason).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import ColumnElement, Float, case, cast, func, literal, select
from sqlalchemy.ext.asyncio import AsyncSession

from tower.core.domain import error_codes as ec
from tower.core.domain.cases import CaseStatus, normalize_status, stored_values
from tower.core.domain.errors import InvalidInput, InvalidTransition
from tower.core.domain.methodology import (
    AGE_CAP_HOURS,
    AGE_DIVISOR,
    REACH_WEIGHT,
    REQUESTS_WEIGHT,
    RISK_WEIGHT,
    QueueScore,
    Risk,
    queue_score,
)
from tower.core.domain.security import Actor, Permission
from tower.core.models.cases import Case
from tower.core.usecases.cases import (
    CaseRef,
    add_case_event,
    lock_case,
    publish_case_event,
)

REACH_MAX = 10**12


@dataclass(frozen=True, slots=True)
class QueueEntry:
    case: Case
    score: QueueScore


def _score_sql() -> ColumnElement[float]:
    """SQL mirror of ``methodology.queue_score`` (same weights, same caps)."""
    age_hours = func.extract("epoch", func.now() - Case.created_at) / 3600.0
    risk = case(
        *((Case.risk == r.value, literal(w)) for r, w in RISK_WEIGHT.items()),
        else_=literal(0.0),
    )
    return (
        REQUESTS_WEIGHT * func.ln(1 + cast(func.greatest(Case.request_count, 0), Float))
        + REACH_WEIGHT * func.log(1 + cast(func.coalesce(Case.reach, 0), Float))
        + risk
        + func.least(func.greatest(age_hours, 0), AGE_CAP_HOURS) / AGE_DIVISOR
        + Case.priority
    )


def _entry(row: Case, now: datetime) -> QueueEntry:
    created = row.created_at if row.created_at.tzinfo else row.created_at.replace(tzinfo=UTC)
    score = queue_score(
        request_count=row.request_count,
        reach=row.reach,
        risk=Risk(row.risk),
        age_hours=(now - created).total_seconds() / 3600,
        adjustment=row.priority,
    )
    return QueueEntry(row, score)


async def list_queue(
    session: AsyncSession, actor: Actor, *, limit: int = 50, offset: int = 0
) -> list[QueueEntry]:
    """Requested cases, highest score first (ties: oldest first)."""
    actor.require(Permission.CASE_READ)
    score = _score_sql()
    rows = (
        await session.scalars(
            select(Case)
            .where(Case.status.in_(stored_values(CaseStatus.REQUESTED)))
            .order_by(score.desc(), Case.id)
            .limit(max(1, min(limit, 200)))
            .offset(max(0, min(offset, 10_000)))
        )
    ).all()
    now = datetime.now(UTC)
    return [_entry(row, now) for row in rows]


async def manage_queue(
    session: AsyncSession,
    actor: Actor,
    ref: CaseRef,
    *,
    reason: str,
    adjustment: int | None = None,
    risk: str | None = None,
    reach: int | None = None,
) -> QueueEntry:
    """Move a case up or down the queue, or set its public criteria (risk, reach).
    Always with a reason, journaled with the before and after values."""
    actor.require(Permission.QUEUE_MANAGE)
    reason = reason.strip()
    if not reason:
        raise InvalidInput("A reason is required for a queue change", code=ec.DOS_REASON_REQUIRED)
    if adjustment is None and risk is None and reach is None:
        raise InvalidInput("Nothing to change", code=ec.DOS_BAD_QUEUE_CHANGE)
    if adjustment is not None and not -100 <= adjustment <= 100:
        raise InvalidInput("Priority out of range (-100..100)", code=ec.DOS_BAD_PRIORITY)
    new_risk: Risk | None = None
    if risk is not None:
        try:
            new_risk = Risk(risk)
        except ValueError:
            raise InvalidInput(
                "Unknown risk", code=ec.DOS_BAD_QUEUE_CHANGE, risk=str(risk)[:32]
            ) from None
    if reach is not None and not 0 <= reach <= REACH_MAX:
        raise InvalidInput("Reach out of range", code=ec.DOS_BAD_QUEUE_CHANGE)
    case_row = await lock_case(session, actor, ref)
    if normalize_status(case_row.status) not in (CaseStatus.REQUESTED, CaseStatus.INVESTIGATING):
        raise InvalidTransition(
            "Only a case in the queue or in investigation can be reprioritized",
            current=normalize_status(case_row.status).value,
        )
    before = {"priority": case_row.priority, "risk": case_row.risk, "reach": case_row.reach}
    if adjustment is not None:
        case_row.priority = adjustment
    if new_risk is not None:
        case_row.risk = new_risk.value
    if reach is not None:
        case_row.reach = reach
    case_row.updated_at = func.now()
    await session.flush()
    await session.refresh(case_row)
    after = {"priority": case_row.priority, "risk": case_row.risk, "reach": case_row.reach}
    await add_case_event(
        session, case_row, actor, "queue", reason=reason, data={"before": before, "after": after}
    )
    await publish_case_event(
        session, "case.queue_changed", case_row, actor, reason=reason, before=before
    )
    return _entry(case_row, datetime.now(UTC))
