"""Case discussions: typed messages, replies, team responses, transfer to the case,
reports and moderation (docs/discussions.md).

A message never changes a verdict: only evidence transferred to the case and answered
objections do. No vote, no score: the thread is chronological.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from tower.core.domain import discussions as dd
from tower.core.domain import error_codes as ec
from tower.core.domain.discussions import (
    EVIDENCE_SIDE,
    OPEN_WHEN_CLOSED,
    RESPONDABLE,
    MessageKind,
    MessageStatus,
    ReportReason,
    ReportStatus,
    ResponseDecision,
)
from tower.core.domain.errors import (
    Conflict,
    InvalidInput,
    NotFound,
    PermissionDenied,
    QuotaExceeded,
    Unauthenticated,
)
from tower.core.domain.quotas import Quota
from tower.core.domain.security import Actor, Permission
from tower.core.events import outbox as events
from tower.core.models.auth import Account, AccountLink, LinkProvider
from tower.core.models.cases import Case, CaseEvidence
from tower.core.models.discussions import CaseDiscussion, DiscussionMessage, DiscussionReport
from tower.core.usecases import cases as case_uc
from tower.core.usecases import quotas
from tower.core.usecases.cases import CaseRef

AGGREGATE = "discussion_message"

__all__ = [
    "MessageView",
    "ReportView",
    "ThreadView",
    "get_thread",
    "handle_report",
    "hide_message",
    "list_reports",
    "post_message",
    "report_message",
    "respond",
    "restore_message",
    "transfer_to_case",
    "update_settings",
]


@dataclass(frozen=True, slots=True)
class MessageView:
    id: str
    parent_id: str | None
    kind: str
    body: str | None
    """``None`` for a hidden message (moderators still see it)."""
    lang: str
    source_url: str | None
    ai_assisted: bool
    author_id: str | None
    author_name: str | None
    post_author: bool
    team: bool
    status: str
    moderation_reason: str | None
    response: str | None
    response_text: str | None
    responded_at: datetime | None
    evidence_id: str | None
    created_at: datetime


@dataclass(frozen=True, slots=True)
class ThreadView:
    case: str
    slow_mode_s: int
    closed: bool
    closed_until: datetime | None
    reason: str | None
    pending: int
    """Objections and correction requests waiting for a team response."""
    handled: int
    messages: list[MessageView]


@dataclass(frozen=True, slots=True)
class ReportView:
    id: str
    message_id: str
    case: str
    reason: str
    note: str | None
    status: str
    reports: int
    """Open reports of the same message."""
    created_at: datetime


# --- helpers ---------------------------------------------------------------------------


def _now() -> datetime:
    return datetime.now(UTC)


def _require_person(actor: Actor) -> int:
    if actor.account_id is None:
        raise Unauthenticated(
            "Signing in is required to write in a discussion", code=ec.DSC_ACCOUNT_REQUIRED
        )
    return actor.account_id


def _parse_id(value: str | uuid.UUID, code: ec.ErrorCode) -> uuid.UUID:
    if isinstance(value, uuid.UUID):
        return value
    try:
        return uuid.UUID(str(value))
    except ValueError:
        raise NotFound("Not found", code=code, id=str(value)[:40]) from None


async def _message(
    session: AsyncSession, actor: Actor, message_id: str | uuid.UUID, *, lock: bool = False
) -> tuple[DiscussionMessage, Case]:
    """The message and its case, if the actor can read the case (else ``NotFound``)."""
    stmt = select(DiscussionMessage).where(
        DiscussionMessage.public_id == _parse_id(message_id, ec.DSC_NOT_FOUND)
    )
    if lock:
        stmt = stmt.with_for_update()
    message = await session.scalar(stmt)
    if message is None:
        raise NotFound("Discussion message not found", code=ec.DSC_NOT_FOUND)
    case = await session.get(Case, message.case_id)
    if case is None or not case_uc._can_see(actor, case):
        raise NotFound("Discussion message not found", code=ec.DSC_NOT_FOUND)
    return message, case


async def _settings(session: AsyncSession, case_id: int) -> CaseDiscussion | None:
    return await session.get(CaseDiscussion, case_id)


async def _is_post_author(session: AsyncSession, account_id: int, case: Case) -> bool:
    """Right of reply: the account has a linked (OAuth-verified) X account that wrote the
    case post."""
    from tower.core.models.ingestion import ContentItem, PlatformAccount

    author_x_id: str | None = None
    if case.content_id is not None:
        author_x_id = await session.scalar(
            select(PlatformAccount.external_id)
            .join(ContentItem, ContentItem.author_account_id == PlatformAccount.id)
            .where(ContentItem.id == case.content_id, PlatformAccount.platform == "x")
        )
    if not author_x_id or not author_x_id.isdigit():
        return False
    linked = await session.scalar(
        select(AccountLink.id).where(
            AccountLink.account_id == account_id,
            AccountLink.provider == LinkProvider.X.value,
            AccountLink.external_id == int(author_x_id),
        )
    )
    return linked is not None


def _payload(message: DiscussionMessage, case: Case, **extra: Any) -> dict[str, Any]:
    return {
        "message_id": str(message.public_id),
        "case_id": str(case.public_id),
        "short_id": case.short_id,
        "kind": message.kind,
        **extra,
    }


async def _publish(
    session: AsyncSession,
    topic: str,
    message: DiscussionMessage,
    case: Case,
    actor: Actor,
    **extra: Any,
) -> None:
    await events.publish(
        session,
        topic,
        _payload(message, case, **extra),
        aggregate_type=AGGREGATE,
        aggregate_id=str(message.public_id),
        actor=actor.label,
    )


# --- reading ---------------------------------------------------------------------------


async def get_thread(
    session: AsyncSession,
    actor: Actor,
    ref: CaseRef,
    *,
    kind: str | None = None,
    after: str | None = None,
    limit: int = 50,
) -> ThreadView:
    """The thread of a case, chronological, optionally filtered by kind."""
    actor.require(Permission.DISCUSSIONS_READ)
    case = await case_uc.get_case(session, actor, ref)
    moderator = actor.can(Permission.DISCUSSIONS_MODERATE)
    limit = max(1, min(limit, dd.PAGE_MAX))
    Parent = DiscussionMessage.__table__.alias("parent")
    stmt = (
        select(DiscussionMessage, Account.display_name, Parent.c.public_id)
        .outerjoin(Account, Account.id == DiscussionMessage.author_account_id)
        .outerjoin(Parent, Parent.c.id == DiscussionMessage.parent_id)
        .where(DiscussionMessage.case_id == case.id)
        .order_by(DiscussionMessage.id)
        .limit(limit)
    )
    if kind:
        stmt = stmt.where(DiscussionMessage.kind == dd.parse_kind(kind).value)
    if after:
        after_id = await session.scalar(
            select(DiscussionMessage.id).where(
                DiscussionMessage.public_id == _parse_id(after, ec.DSC_NOT_FOUND),
                DiscussionMessage.case_id == case.id,
            )
        )
        if after_id is None:
            raise NotFound("Discussion message not found", code=ec.DSC_NOT_FOUND)
        stmt = stmt.where(DiscussionMessage.id > after_id)
    rows = (await session.execute(stmt)).all()
    evidence_ids = {m.evidence_id for m, _, _ in rows if m.evidence_id is not None}
    evidence_public: dict[int, uuid.UUID] = {}
    if evidence_ids:
        evidence_public = dict(
            (
                await session.execute(
                    select(CaseEvidence.id, CaseEvidence.public_id).where(
                        CaseEvidence.id.in_(evidence_ids)
                    )
                )
            ).all()
        )
    messages = []
    for m, name, parent_public in rows:
        hidden = m.status == MessageStatus.HIDDEN.value and not moderator
        messages.append(
            MessageView(
                id=str(m.public_id),
                parent_id=None if parent_public is None else str(parent_public),
                kind=m.kind,
                body=None if hidden else m.body,
                lang=m.lang,
                source_url=None if hidden else m.source_url,
                ai_assisted=m.ai_assisted,
                author_id=None if m.author_account_id is None else str(m.author_account_id),
                author_name=name,
                post_author=m.post_author,
                team=m.team,
                status=m.status,
                moderation_reason=m.moderation_reason,
                response=m.response,
                response_text=m.response_text,
                responded_at=m.responded_at,
                evidence_id=(
                    None
                    if m.evidence_id is None or m.evidence_id not in evidence_public
                    else str(evidence_public[m.evidence_id])
                ),
                created_at=m.created_at,
            )
        )
    counts = dict(
        (
            await session.execute(
                select(DiscussionMessage.response, func.count())
                .where(
                    DiscussionMessage.case_id == case.id,
                    DiscussionMessage.response.is_not(None),
                )
                .group_by(DiscussionMessage.response)
            )
        ).all()
    )
    settings = await _settings(session, case.id)
    now = _now()
    closed = settings is not None and dd.is_closed(settings.closed_at, settings.closed_until, now)
    return ThreadView(
        case=case.short_id,
        slow_mode_s=0 if settings is None else settings.slow_mode_s,
        closed=closed,
        closed_until=settings.closed_until if settings is not None and closed else None,
        reason=settings.reason if settings is not None else None,
        pending=int(counts.get(ResponseDecision.PENDING.value, 0)),
        handled=int(
            counts.get(ResponseDecision.ACCEPTED.value, 0)
            + counts.get(ResponseDecision.REJECTED.value, 0)
        ),
        messages=messages,
    )


# --- writing ---------------------------------------------------------------------------


async def post_message(
    session: AsyncSession,
    actor: Actor,
    ref: CaseRef,
    *,
    kind: str,
    body: str,
    lang: str,
    source_url: str | None = None,
    parent_id: str | None = None,
    ai_assisted: bool = False,
) -> DiscussionMessage:
    """Post a typed message (or a reply). A closed thread only accepts correction
    requests; slow mode spaces the messages of one account; daily quota
    ``discussions.post``. Moderators and team members are not slowed down."""
    actor.require(Permission.DISCUSSIONS_POST)
    account_id = _require_person(actor)
    message_kind = dd.parse_kind(kind)
    text = dd.clean_text(body, field="body", limit=dd.MAX_BODY) or ""
    language = dd.clean_lang(lang)
    url = dd.clean_url(source_url)
    case = await case_uc.get_case(session, actor, ref)
    moderator = actor.can(Permission.DISCUSSIONS_MODERATE)
    team = actor.can(Permission.CASE_RESPOND)
    settings = await _settings(session, case.id)
    now = _now()
    if (
        settings is not None
        and dd.is_closed(settings.closed_at, settings.closed_until, now)
        and message_kind not in OPEN_WHEN_CLOSED
        and not moderator
    ):
        raise Conflict("The discussion is closed", code=ec.DSC_THREAD_CLOSED, case=case.short_id)
    if settings is not None and settings.slow_mode_s > 0 and not (moderator or team):
        last = await session.scalar(
            select(func.max(DiscussionMessage.created_at)).where(
                DiscussionMessage.case_id == case.id,
                DiscussionMessage.author_account_id == account_id,
            )
        )
        wait = dd.slow_mode_wait(last, settings.slow_mode_s, now)
        if wait > 0:
            raise QuotaExceeded(
                "Slow mode: wait before posting again",
                code=ec.DSC_SLOW_MODE,
                retry_after_s=wait,
            )
    parent: DiscussionMessage | None = None
    if parent_id is not None:
        parent = await session.scalar(
            select(DiscussionMessage).where(
                DiscussionMessage.public_id == _parse_id(parent_id, ec.DSC_BAD_PARENT),
                DiscussionMessage.case_id == case.id,
            )
        )
        if parent is None or parent.status != MessageStatus.VISIBLE.value:
            raise InvalidInput("Invalid parent message", code=ec.DSC_BAD_PARENT)
    await quotas.consume(session, actor, Quota.DISCUSSIONS_POST)
    message = DiscussionMessage(
        case_id=case.id,
        # One level of thread: a reply to a reply hangs on the top-level message.
        parent_id=None if parent is None else (parent.parent_id or parent.id),
        kind=message_kind.value,
        body=text,
        lang=language,
        source_url=url,
        ai_assisted=ai_assisted,
        author_account_id=account_id,
        author_label=actor.label,
        post_author=await _is_post_author(session, account_id, case),
        team=team,
        response=ResponseDecision.PENDING.value if message_kind in RESPONDABLE else None,
    )
    session.add(message)
    await session.flush()
    await session.refresh(message)
    await _publish(
        session,
        "discussion.message_posted",
        message,
        case,
        actor,
        parent_id=None if parent is None else str(parent.public_id),
        lang=language,
        post_author=message.post_author,
        team=team,
        excerpt=text[:200],
    )
    return message


async def respond(
    session: AsyncSession,
    actor: Actor,
    message_id: str | uuid.UUID,
    *,
    decision: str,
    text: str,
) -> DiscussionMessage:
    """Reasoned team response to a method objection or a correction request (accepted:
    the case is corrected; rejected: with the reason). A response can be revised."""
    actor.require(Permission.CASE_RESPOND)
    message, case = await _message(session, actor, message_id, lock=True)
    if MessageKind(message.kind) not in RESPONDABLE:
        raise Conflict("This message kind receives no team response", code=ec.DSC_NOT_RESPONDABLE)
    if actor.account_id is not None and message.author_account_id == actor.account_id:
        raise PermissionDenied("You cannot answer your own message", code=ec.DSC_OWN_MESSAGE)
    if decision not in (ResponseDecision.ACCEPTED.value, ResponseDecision.REJECTED.value):
        raise InvalidInput("Unknown decision", code=ec.DSC_BAD_MESSAGE, field="decision")
    reason = dd.clean_text(text, field="text", limit=dd.MAX_BODY) or ""
    revision = message.response != ResponseDecision.PENDING.value
    message.response = decision
    message.response_text = reason
    message.responded_by = actor.label
    message.responded_at = _now()
    await session.flush()
    await _publish(
        session, "discussion.responded", message, case, actor, decision=decision, revision=revision
    )
    return message


async def hide_message(
    session: AsyncSession, actor: Actor, message_id: str | uuid.UUID, *, reason: str
) -> DiscussionMessage:
    """Hide a message with a public reason (``discussions:moderate``)."""
    actor.require(Permission.DISCUSSIONS_MODERATE)
    why = dd.clean_text(reason, field="reason", limit=dd.MAX_REASON) or ""
    message, case = await _message(session, actor, message_id, lock=True)
    if message.status == MessageStatus.HIDDEN.value:
        return message
    await _hide(session, actor, message, case, why)
    return message


async def _hide(
    session: AsyncSession, actor: Actor, message: DiscussionMessage, case: Case, reason: str
) -> None:
    message.status = MessageStatus.HIDDEN.value
    message.moderation_reason = reason
    message.moderated_by = actor.label
    message.moderated_at = _now()
    await session.flush()
    await _publish(session, "discussion.message_hidden", message, case, actor, reason=reason)


async def restore_message(
    session: AsyncSession, actor: Actor, message_id: str | uuid.UUID
) -> DiscussionMessage:
    actor.require(Permission.DISCUSSIONS_MODERATE)
    message, case = await _message(session, actor, message_id, lock=True)
    if message.status == MessageStatus.VISIBLE.value:
        return message
    message.status = MessageStatus.VISIBLE.value
    message.moderation_reason = None
    message.moderated_by = actor.label
    message.moderated_at = _now()
    await session.flush()
    await _publish(session, "discussion.message_restored", message, case, actor)
    return message


async def transfer_to_case(
    session: AsyncSession,
    actor: Actor,
    message_id: str | uuid.UUID,
    *,
    source_rank: str,
    summary: str | None = None,
    quote: str | None = None,
) -> CaseEvidence:
    """Transfer a sourced element for or against the claim to the case, as evidence (by
    its author, or by a reviewer). It then follows the method: accepted at once for the
    investigator, proposed otherwise (``cases:contribute``, quota)."""
    from tower.core.usecases import case_instruction

    message, case = await _message(session, actor, message_id, lock=True)
    if actor.account_id is None or message.author_account_id != actor.account_id:
        actor.require(Permission.CASE_REVIEW)
    side = EVIDENCE_SIDE.get(MessageKind(message.kind))
    if (
        side is None
        or message.source_url is None
        or message.status != MessageStatus.VISIBLE.value
        or message.evidence_id is not None
    ):
        raise Conflict(
            "This message cannot be transferred to the case", code=ec.DSC_NOT_TRANSFERABLE
        )
    evidence = await case_instruction.add_evidence(
        session,
        actor,
        case.public_id,
        side=side.value,
        summary=(summary or message.body)[:2000],
        source_rank=source_rank,
        url=message.source_url,
        quote=quote,
        ai_assisted=message.ai_assisted,
    )
    message.evidence_id = evidence.id
    await session.flush()
    await _publish(
        session,
        "discussion.message_transferred",
        message,
        case,
        actor,
        evidence_id=str(evidence.public_id),
    )
    return evidence


async def report_message(
    session: AsyncSession,
    actor: Actor,
    message_id: str | uuid.UUID,
    *,
    reason: str,
    note: str | None = None,
) -> DiscussionReport:
    """Report a message to the moderators (signed-in people, once per message)."""
    actor.require(Permission.DISCUSSIONS_READ)
    account_id = _require_person(actor)
    try:
        why = ReportReason(reason).value
    except ValueError:
        raise InvalidInput("Unknown report reason", code=ec.DSC_BAD_MESSAGE) from None
    text = dd.clean_text(note, field="note", limit=dd.MAX_REASON, required=False)
    message, case = await _message(session, actor, message_id)
    if message.author_account_id == account_id:
        raise PermissionDenied("You cannot report your own message", code=ec.DSC_OWN_MESSAGE)
    existing = await session.scalar(
        select(DiscussionReport.id).where(
            DiscussionReport.message_id == message.id,
            DiscussionReport.reporter_account_id == account_id,
        )
    )
    if existing is not None:
        raise Conflict("Message already reported", code=ec.DSC_ALREADY_REPORTED)
    report = DiscussionReport(
        message_id=message.id, reporter_account_id=account_id, reason=why, note=text
    )
    session.add(report)
    await session.flush()
    await session.refresh(report)
    await _publish(
        session,
        "discussion.message_reported",
        message,
        case,
        actor,
        report_id=str(report.public_id),
        reason=why,
    )
    return report


async def list_reports(
    session: AsyncSession, actor: Actor, *, status: str = "open", limit: int = 50
) -> list[ReportView]:
    """Reports to handle, oldest first (``discussions:moderate``)."""
    actor.require(Permission.DISCUSSIONS_MODERATE)
    try:
        wanted = ReportStatus(status).value
    except ValueError:
        raise InvalidInput("Unknown report status", code=ec.DSC_BAD_MESSAGE) from None
    rows = (
        await session.execute(
            select(DiscussionReport, DiscussionMessage.public_id, Case.short_id)
            .join(DiscussionMessage, DiscussionMessage.id == DiscussionReport.message_id)
            .join(Case, Case.id == DiscussionMessage.case_id)
            .where(DiscussionReport.status == wanted)
            .order_by(DiscussionReport.created_at, DiscussionReport.id)
            .limit(max(1, min(limit, dd.PAGE_MAX)))
        )
    ).all()
    message_ids = {r.message_id for r, _, _ in rows}
    per_message: dict[int, int] = {}
    if message_ids:
        per_message = dict(
            (
                await session.execute(
                    select(DiscussionReport.message_id, func.count())
                    .where(
                        DiscussionReport.message_id.in_(message_ids),
                        DiscussionReport.status == ReportStatus.OPEN.value,
                    )
                    .group_by(DiscussionReport.message_id)
                )
            ).all()
        )
    return [
        ReportView(
            id=str(r.public_id),
            message_id=str(message_public),
            case=short_id,
            reason=r.reason,
            note=r.note,
            status=r.status,
            reports=int(per_message.get(r.message_id, 0)),
            created_at=r.created_at,
        )
        for r, message_public, short_id in rows
    ]


async def handle_report(
    session: AsyncSession,
    actor: Actor,
    report_id: str | uuid.UUID,
    *,
    decision: str,
    reason: str | None = None,
) -> int:
    """Uphold (the message is hidden, with the reason) or dismiss a report. Every open
    report of the same message gets the same decision. Returns the reports closed."""
    actor.require(Permission.DISCUSSIONS_MODERATE)
    if decision not in (ReportStatus.UPHELD.value, ReportStatus.DISMISSED.value):
        raise InvalidInput("Unknown decision", code=ec.DSC_BAD_MESSAGE, field="decision")
    report = await session.scalar(
        select(DiscussionReport)
        .where(
            DiscussionReport.public_id == _parse_id(report_id, ec.DSC_REPORT_NOT_FOUND),
            DiscussionReport.status == ReportStatus.OPEN.value,
        )
        .with_for_update()
    )
    if report is None:
        raise NotFound("Report not found", code=ec.DSC_REPORT_NOT_FOUND)
    message = await session.get(DiscussionMessage, report.message_id, with_for_update=True)
    case = None if message is None else await session.get(Case, message.case_id)
    if message is None or case is None:
        raise NotFound("Report not found", code=ec.DSC_REPORT_NOT_FOUND)
    why = dd.clean_text(reason, field="reason", limit=dd.MAX_REASON, required=False)
    if decision == ReportStatus.UPHELD.value and message.status == MessageStatus.VISIBLE.value:
        await _hide(session, actor, message, case, why or f"report: {report.reason}")
    result = await session.execute(
        update(DiscussionReport)
        .where(
            DiscussionReport.message_id == message.id,
            DiscussionReport.status == ReportStatus.OPEN.value,
        )
        .values(status=decision, handled_by=actor.label, handled_at=func.now())
        .execution_options(synchronize_session=False)
    )
    closed = int(result.rowcount)  # type: ignore[attr-defined]
    await _publish(
        session,
        "discussion.report_handled",
        message,
        case,
        actor,
        report_id=str(report.public_id),
        decision=decision,
        reports=closed,
    )
    return closed


async def update_settings(
    session: AsyncSession,
    actor: Actor,
    ref: CaseRef,
    *,
    slow_mode_s: int | None = None,
    closed: bool | None = None,
    closed_until: datetime | None = None,
    reason: str | None = None,
) -> CaseDiscussion:
    """Slow mode and temporary closure of a thread (``discussions:moderate``). Closing
    needs a reason and an end (at most 30 days); correction requests stay open."""
    actor.require(Permission.DISCUSSIONS_MODERATE)
    case = await case_uc.lock_case(session, actor, ref)
    why = dd.clean_text(reason, field="reason", limit=dd.MAX_REASON, required=False)
    now = _now()
    if slow_mode_s is not None and not 0 <= slow_mode_s <= dd.MAX_SLOW_MODE_S:
        raise InvalidInput("Invalid slow mode", code=ec.DSC_BAD_SETTINGS, field="slow_mode_s")
    if closed:
        if why is None:
            raise InvalidInput("Closing needs a reason", code=ec.DSC_BAD_SETTINGS, field="reason")
        if closed_until is None or closed_until.tzinfo is None:
            raise InvalidInput(
                "Closing needs an end date", code=ec.DSC_BAD_SETTINGS, field="closed_until"
            )
        if not now < closed_until <= now + dd.MAX_CLOSURE:
            raise InvalidInput(
                "The closure ends within 30 days", code=ec.DSC_BAD_SETTINGS, field="closed_until"
            )
    settings = await _settings(session, case.id)
    if settings is None:
        settings = CaseDiscussion(case_id=case.id, slow_mode_s=0, updated_by=actor.label)
        session.add(settings)
    if slow_mode_s is not None:
        settings.slow_mode_s = slow_mode_s
    if closed is True:
        settings.closed_at = now
        settings.closed_until = closed_until
    elif closed is False:
        settings.closed_at = None
        settings.closed_until = None
    if why is not None:
        settings.reason = why
    settings.updated_by = actor.label
    settings.updated_at = now
    await session.flush()
    await events.publish(
        session,
        "discussion.settings_changed",
        {
            "case_id": str(case.public_id),
            "short_id": case.short_id,
            "slow_mode_s": settings.slow_mode_s,
            "closed": dd.is_closed(settings.closed_at, settings.closed_until, now),
            "closed_until": None
            if settings.closed_until is None
            else settings.closed_until.isoformat(),
            "reason": settings.reason,
        },
        aggregate_type=case_uc.AGGREGATE,
        aggregate_id=str(case.public_id),
        actor=actor.label,
    )
    return settings
