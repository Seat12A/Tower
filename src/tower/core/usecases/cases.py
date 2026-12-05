from __future__ import annotations

import uuid
from collections.abc import Sequence
from typing import Any

from sqlalchemy import ColumnElement, func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from tower.core.domain import error_codes as ec
from tower.core.domain.cases import (
    INITIAL_STATUS,
    OPEN_STATUSES,
    REASON_REQUIRED,
    CaseKind,
    CaseStatus,
    check_transition,
    normalize_status,
    parse_publication_url,
    stored_values,
    transition_permission,
)
from tower.core.domain.errors import (
    Conflict,
    InvalidInput,
    InvalidTransition,
    NotFound,
    PermissionDenied,
)
from tower.core.domain.ids import parse_ref
from tower.core.domain.quotas import Quota
from tower.core.domain.security import Actor, Permission
from tower.core.events.outbox import publish
from tower.core.models.cases import Case, CaseEvent, CaseRequest, CaseVerdict
from tower.core.usecases import quotas

AGGREGATE = "case"


def case_payload(d: Case) -> dict[str, Any]:
    """Representation published in events (X IDs as strings)."""
    return {
        "public_id": str(d.public_id),
        "short_id": d.short_id,
        "kind": d.kind,
        "status": normalize_status(d.status).value,
        "x_post_id": None if d.x_post_id is None else str(d.x_post_id),
        "title": d.title,
        "priority": d.priority,
        "assigned_to": None if d.assigned_to is None else str(d.assigned_to),
        "published_url": d.published_url,
        "discord_thread_id": None if d.discord_thread_id is None else str(d.discord_thread_id),
        "request_count": d.request_count,
        "risk": d.risk,
        "investigator_id": None if d.investigator_id is None else str(d.investigator_id),
        "version": d.version,
    }


def requester_key(actor: Actor) -> str:
    """Stable requester identity (the channel is left out: one person, one request)."""
    return f"{actor.kind.value}:{actor.id}" if actor.id else actor.kind.value


async def add_case_event(
    session: AsyncSession,
    case: Case,
    actor: Actor,
    kind: str,
    *,
    reason: str | None = None,
    data: dict[str, Any] | None = None,
) -> None:
    """History row for a step of the instruction (not a transition: same status)."""
    status = normalize_status(case.status).value
    session.add(
        CaseEvent(
            case_id=case.id,
            from_status=status,
            to_status=status,
            kind=kind,
            actor=actor.label,
            reason=reason,
            data=data or {},
        )
    )


async def publish_case_event(
    session: AsyncSession, topic: str, case: Case, actor: Actor, **extra: Any
) -> None:
    """Publish ``topic`` with the case payload (the action log entry comes with it)."""
    await publish(
        session,
        topic,
        {**case_payload(case), **extra},
        aggregate_type=AGGREGATE,
        aggregate_id=str(case.public_id),
        actor=actor.label,
    )


def is_investigator(actor: Actor, case: Case) -> bool:
    if actor.account_id is not None and case.investigator_id == actor.account_id:
        return True
    # Legacy cases taken through the bot before session 4 only carry the Discord ID.
    return (
        case.investigator_id is None
        and actor.discord_id is not None
        and case.assigned_to == actor.discord_id
    )


def require_investigator(actor: Actor, case: Case) -> None:
    actor.require(Permission.CASE_REVIEW)
    if not is_investigator(actor, case):
        raise PermissionDenied(
            "Only the case investigator can do this",
            code=ec.DOS_NOT_INVESTIGATOR,
            case=case.short_id,
        )


async def lock_case(session: AsyncSession, actor: Actor, ref: CaseRef) -> Case:
    """The case row, locked for the rest of the transaction (``NotFound`` if hidden)."""
    case = await session.scalar(select(Case).where(case_ref(ref)).with_for_update())
    if case is None or not _can_see(actor, case):
        raise NotFound("Case not found", code=ec.DOS_NOT_FOUND, case=str(ref))
    return case


async def open_case(
    session: AsyncSession,
    actor: Actor,
    *,
    kind: CaseKind,
    x_post_id: int | None = None,
    content_id: int | None = None,
    title: str | None = None,
    priority: int = 0,
    reason: str | None = None,
) -> Case:
    """Request a fact-check. A content that already has an open case gets no second
    one: the request joins it (one request per person, ``case.requested``)."""
    actor.require(Permission.CASE_CREATE)
    if not -100 <= priority <= 100:
        raise InvalidInput("Priority out of range (-100..100)", code=ec.DOS_BAD_PRIORITY)
    if priority and not actor.can(Permission.QUEUE_MANAGE):
        # A queue adjustment is a queue:manage decision, never part of a request.
        priority = 0
    existing = await find_open_case(session, x_post_id, content_id)
    if existing is not None:
        await _add_request(session, actor, existing)
        return existing
    await quotas.consume(session, actor, Quota.CASES_CREATE)
    case = Case(
        kind=kind.value,
        status=INITIAL_STATUS.value,
        x_post_id=x_post_id,
        content_id=content_id,
        title=title,
        priority=priority,
        opened_by=actor.label,
    )
    if actor.account_id is None:
        case.request_count = 0  # opened by a service (radar, pipeline): no person asked
    session.add(case)
    await session.flush()
    if actor.account_id is not None:
        session.add(CaseRequest(case_id=case.id, requester=requester_key(actor)))
    await session.refresh(case)
    session.add(
        CaseEvent(
            case_id=case.id,
            from_status=None,
            to_status=case.status,
            actor=actor.label,
            reason=reason,
        )
    )
    await publish(
        session,
        "case.opened",
        case_payload(case),
        aggregate_type=AGGREGATE,
        aggregate_id=str(case.public_id),
        actor=actor.label,
    )
    return case


async def find_open_case(
    session: AsyncSession, x_post_id: int | None, content_id: int | None
) -> Case | None:
    if x_post_id is None and content_id is None:
        return None
    match = Case.content_id == content_id if content_id is not None else Case.x_post_id == x_post_id
    open_values = [v for s in OPEN_STATUSES for v in stored_values(s)]
    return await session.scalar(
        select(Case)
        .where(match, Case.status.in_(open_values))
        .order_by(Case.id)
        .limit(1)
        .with_for_update()
    )


async def _add_request(session: AsyncSession, actor: Actor, case: Case) -> bool:
    """Count one more distinct requester; ``False`` if this person already asked or
    if the actor is not a person (a service reaching an open case)."""
    if actor.account_id is None:
        return False
    inserted = await session.scalar(
        pg_insert(CaseRequest)
        .values(case_id=case.id, requester=requester_key(actor))
        .on_conflict_do_nothing()
        .returning(CaseRequest.case_id)
    )
    if inserted is None:
        return False
    count = await session.scalar(
        select(func.count()).select_from(CaseRequest).where(CaseRequest.case_id == case.id)
    )
    case.request_count = int(count or 0)
    case.updated_at = func.now()
    await session.flush()
    await session.refresh(case)
    await add_case_event(session, case, actor, "request")
    await publish_case_event(session, "case.requested", case, actor)
    return True


async def request_case(session: AsyncSession, actor: Actor, ref: CaseRef) -> Case:
    """« Me too »: one more person asks for this fact-check (queue criterion)."""
    actor.require(Permission.CASE_CREATE)
    case = await lock_case(session, actor, ref)
    if normalize_status(case.status) not in OPEN_STATUSES:
        raise InvalidTransition(
            "Only an open case can be requested",
            current=normalize_status(case.status).value,
        )
    await _add_request(session, actor, case)
    return case


CaseRef = uuid.UUID | str
"""A case's short id (shown everywhere) or its full public id."""


def case_ref(ref: CaseRef) -> ColumnElement[bool]:
    """``WHERE`` clause selecting the case named by ``ref``: an exact short id or a full
    public id. A short id is never a prefix search: a published link stays valid when a
    later case shares its first characters. ``InvalidInput`` for a malformed ``ref``."""
    parsed = ref if isinstance(ref, uuid.UUID) else parse_ref(ref)
    if isinstance(parsed, uuid.UUID):
        return Case.public_id == parsed
    return Case.short_id == parsed


async def get_case(session: AsyncSession, actor: Actor, ref: CaseRef) -> Case:
    case = await session.scalar(select(Case).where(case_ref(ref)))
    if case is None or not _can_see(actor, case):
        raise NotFound("Case not found", code=ec.DOS_NOT_FOUND, case=str(ref))
    return case


async def link_discord_thread(
    session: AsyncSession, actor: Actor, ref: CaseRef, thread_id: int
) -> None:
    """Record the Discord forum post showing the case. Operational marker, like
    ``mark_draft_notified``: no audit, no event, no version bump."""
    actor.require(Permission.CASE_READ)
    if not 0 < thread_id < 2**63:
        raise InvalidInput("Invalid Discord thread id", code=ec.DOS_BAD_THREAD_ID)
    result = await session.execute(
        update(Case)
        .where(case_ref(ref))
        .values(discord_thread_id=thread_id)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount == 0:  # type: ignore[attr-defined]
        raise NotFound("Case not found", code=ec.DOS_NOT_FOUND, case=str(ref))


async def list_cases(
    session: AsyncSession,
    actor: Actor,
    *,
    status: CaseStatus | None = None,
    kind: CaseKind | None = None,
    limit: int = 50,
    before_id: int | None = None,
) -> Sequence[Case]:
    stmt = select(Case).order_by(Case.id.desc()).limit(min(max(limit, 1), 200))
    if not actor.can(Permission.CASE_READ):
        actor.require(Permission.CASE_READ_PUBLIC)
        stmt = stmt.where(Case.status.in_(stored_values(CaseStatus.PUBLISHED)))
    if status is not None:
        stmt = stmt.where(Case.status.in_(stored_values(status)))
    if kind is not None:
        stmt = stmt.where(Case.kind == kind.value)
    if before_id is not None:
        stmt = stmt.where(Case.id < before_id)
    return (await session.scalars(stmt)).all()


DEDICATED_TARGETS = frozenset({CaseStatus.REVIEWING, CaseStatus.PUBLISHED})
"""Reached only through their use cases (submit a verdict, validate it), which check
the methodology; ``transition`` refuses them."""


async def transition(
    session: AsyncSession,
    actor: Actor,
    ref: CaseRef,
    target: CaseStatus,
    *,
    reason: str | None = None,
    expected_version: int | None = None,
    published_url: str | None = None,
) -> Case:
    """Take, hand back, send back, close or reopen a case. Locks the row so two
    reviewers cannot race. Submitting and validating have their own use cases
    (``case_verdicts``); a legacy target is translated."""
    target = normalize_status(target)
    if published_url:
        raise InvalidInput(
            "published_url is only accepted by POST /v1/cases/{id}/publish",
            code=ec.DOS_PUBLICATION_URL_UNEXPECTED,
        )
    if target in DEDICATED_TARGETS:
        raise InvalidTransition(
            "Submit or validate the verdict through its own endpoint",
            target=target.value,
            hint="POST /v1/cases/{id}/verdict/submit or /v1/cases/{id}/validate",
        )
    case = await lock_case(session, actor, ref)
    return await apply_transition(
        session, actor, case, target, reason=reason, expected_version=expected_version
    )


async def apply_transition(
    session: AsyncSession,
    actor: Actor,
    case: Case,
    target: CaseStatus,
    *,
    reason: str | None = None,
    expected_version: int | None = None,
    data: dict[str, Any] | None = None,
    check_permission: bool = True,
) -> Case:
    """Move a locked case to ``target``: graph, permission, reason, assignment, history
    and ``case.transitioned`` in the same transaction. Callers that reach a dedicated
    target have checked the methodology first."""
    if expected_version is not None and case.version != expected_version:
        raise Conflict(
            "The case was modified in the meantime",
            expected=expected_version,
            current=case.version,
        )
    kind = CaseKind(case.kind)
    current = normalize_status(case.status)
    target = normalize_status(target)
    if check_permission:
        actor.require(transition_permission(current, target))
    check_transition(kind, current, target)
    reason = reason.strip()[:2000] if reason and reason.strip() else None
    if (current, target) in REASON_REQUIRED and not reason:
        raise InvalidInput(
            "A reason is required for this transition",
            code=ec.DOS_REASON_REQUIRED,
            current=current.value,
            target=target.value,
        )
    # Handing back: the investigator, or queue:manage for someone else's case.
    handing_back = (current, target) == (CaseStatus.INVESTIGATING, CaseStatus.REQUESTED)
    if handing_back and not is_investigator(actor, case):
        actor.require(Permission.QUEUE_MANAGE)
    if target is CaseStatus.INVESTIGATING and current is CaseStatus.REQUESTED:
        case.investigator_id = actor.account_id
        case.assigned_to = actor.discord_id
    elif target is CaseStatus.REQUESTED:
        case.investigator_id = None
        case.assigned_to = None
    if current is CaseStatus.REVIEWING and target is not CaseStatus.PUBLISHED:
        # Leaving review without validation: a submitted verdict goes back to draft,
        # otherwise it could be neither edited, nor submitted again, nor reviewed.
        reverted = await session.scalar(
            update(CaseVerdict)
            .where(CaseVerdict.case_id == case.id, CaseVerdict.status == "submitted")
            .values(status="draft", submitted_at=None, updated_at=func.now())
            .returning(CaseVerdict.version)
        )
        if reverted is not None:
            data = {**(data or {}), "verdict_reverted_to_draft": reverted}
    case.status = target.value
    case.updated_at = func.now()
    await session.flush()
    await session.refresh(case)

    session.add(
        CaseEvent(
            case_id=case.id,
            from_status=current.value,
            to_status=target.value,
            actor=actor.label,
            reason=reason,
            data=data or {},
        )
    )
    await publish(
        session,
        "case.transitioned",
        {**case_payload(case), "from": current.value, "to": target.value, "reason": reason},
        aggregate_type=AGGREGATE,
        aggregate_id=str(case.public_id),
        actor=actor.label,
    )
    return case


async def mark_published(
    session: AsyncSession,
    actor: Actor,
    ref: CaseRef,
    url: str,
    *,
    expected_version: int | None = None,
) -> Case:
    """Record the X post of a published case: the team posted on X and pastes the
    link (never automatic). The case must already be published (verdict validated)."""
    actor.require(Permission.CASE_PUBLISH)
    if not url:
        raise InvalidInput(
            "The X publication link is required", code=ec.DOS_PUBLICATION_URL_REQUIRED
        )
    post_id = parse_publication_url(url)
    case = await lock_case(session, actor, ref)
    if expected_version is not None and case.version != expected_version:
        raise Conflict(
            "The case was modified in the meantime",
            expected=expected_version,
            current=case.version,
        )
    if normalize_status(case.status) is not CaseStatus.PUBLISHED:
        raise InvalidTransition(
            "Validate the verdict before recording its X publication",
            current=normalize_status(case.status).value,
        )
    case.published_url = url.strip()
    case.updated_at = func.now()
    await session.flush()
    await session.refresh(case)
    await add_case_event(
        session, case, actor, "transition", data={"publication_post_id": str(post_id)}
    )
    await publish_case_event(
        session, "case.x_published", case, actor, publication_post_id=str(post_id)
    )
    return case


async def history(session: AsyncSession, actor: Actor, ref: CaseRef) -> Sequence[CaseEvent]:
    actor.require(Permission.CASE_READ)
    case = await get_case(session, actor, ref)
    stmt = select(CaseEvent).where(CaseEvent.case_id == case.id).order_by(CaseEvent.id)
    return (await session.scalars(stmt)).all()


def _can_see(actor: Actor, case: Case) -> bool:
    if actor.can(Permission.CASE_READ):
        return True
    return (
        actor.can(Permission.CASE_READ_PUBLIC)
        and normalize_status(case.status) is CaseStatus.PUBLISHED
    )
