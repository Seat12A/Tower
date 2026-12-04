"""Case discussions: typed messages, team responses, reports and moderation."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Path, Query
from pydantic import BaseModel, ConfigDict, Field

from tower.core.domain import discussions as dd
from tower.core.models.discussions import DiscussionMessage
from tower.core.usecases import discussions as uc
from tower.gate.deps import ActorDep, ReadSession, WriteSession
from tower.gate.schemas import CaseId

router = APIRouter(tags=["discussions"])

MessageId = Annotated[uuid.UUID, Path(description="Id of the discussion message")]
ReportId = Annotated[uuid.UUID, Path(description="Id of the report")]


class MessageOut(BaseModel):
    id: str
    parent_id: str | None
    kind: str
    body: str | None
    """``null`` when hidden (moderators still read it)."""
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
    """``pending``, ``accepted`` or ``rejected`` for objections and correction requests."""
    response_text: str | None
    responded_at: datetime | None
    evidence_id: str | None
    created_at: datetime

    @classmethod
    def of(cls, m: uc.MessageView) -> MessageOut:
        return cls(
            id=m.id,
            parent_id=m.parent_id,
            kind=m.kind,
            body=m.body,
            lang=m.lang,
            source_url=m.source_url,
            ai_assisted=m.ai_assisted,
            author_id=m.author_id,
            author_name=m.author_name,
            post_author=m.post_author,
            team=m.team,
            status=m.status,
            moderation_reason=m.moderation_reason,
            response=m.response,
            response_text=m.response_text,
            responded_at=m.responded_at,
            evidence_id=m.evidence_id,
            created_at=m.created_at,
        )


class ThreadOut(BaseModel):
    case: str
    slow_mode_s: int
    closed: bool
    closed_until: datetime | None
    reason: str | None
    summary: dict[str, int]
    """``pending`` (answers expected) and ``handled`` (answered) counts."""
    messages: list[MessageOut]


class PostIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: str = Field(max_length=40)
    body: str = Field(max_length=dd.MAX_BODY * 2)
    lang: str = Field(max_length=8)
    source_url: str | None = Field(default=None, max_length=dd.MAX_URL * 2)
    parent_id: str | None = Field(default=None, max_length=36)
    ai_assisted: bool = False


class PostedOut(BaseModel):
    id: str
    kind: str
    created_at: datetime
    response: str | None
    post_author: bool
    team: bool


class ReasonIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str = Field(max_length=dd.MAX_REASON * 2)


class RestoreIn(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ResponseIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["accepted", "rejected"]
    text: str = Field(max_length=dd.MAX_BODY * 2)


class MessageStateOut(BaseModel):
    id: str
    status: str
    moderation_reason: str | None
    response: str | None
    response_text: str | None
    responded_at: datetime | None


def _state(row: DiscussionMessage) -> MessageStateOut:
    return MessageStateOut(
        id=str(row.public_id),
        status=row.status,
        moderation_reason=row.moderation_reason,
        response=row.response,
        response_text=row.response_text,
        responded_at=row.responded_at,
    )


class TransferIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_rank: str = Field(max_length=20, description="primary | official | press | other")
    summary: str | None = Field(default=None, max_length=4000)
    quote: str | None = Field(default=None, max_length=4000)


class TransferOut(BaseModel):
    evidence_id: str
    status: str


class ReportIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str = Field(max_length=40, description="attack | off_topic | spam | camp_call | other")
    note: str | None = Field(default=None, max_length=dd.MAX_REASON * 2)


class ReportCreated(BaseModel):
    id: str


class ReportOut(BaseModel):
    id: str
    message_id: str
    case: str
    reason: str
    note: str | None
    status: str
    reports: int
    created_at: datetime


class ReportList(BaseModel):
    items: list[ReportOut]


class ReportDecisionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["upheld", "dismissed"]
    reason: str | None = Field(default=None, max_length=dd.MAX_REASON * 2)


class ReportClosed(BaseModel):
    closed: int


class SettingsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    slow_mode_s: int | None = Field(default=None, ge=0, le=dd.MAX_SLOW_MODE_S)
    closed: bool | None = None
    closed_until: datetime | None = None
    reason: str | None = Field(default=None, max_length=dd.MAX_REASON * 2)


class SettingsOut(BaseModel):
    slow_mode_s: int
    closed: bool
    closed_until: datetime | None
    reason: str | None


@router.get("/v1/cases/{case_id}/discussion", response_model=ThreadOut)
async def get_discussion(
    case_id: CaseId,
    actor: ActorDep,
    session: ReadSession,
    kind: Annotated[str | None, Query(max_length=40)] = None,
    after: Annotated[str | None, Query(max_length=64)] = None,
    limit: Annotated[int, Query(ge=1, le=dd.PAGE_MAX)] = 50,
) -> ThreadOut:
    """Thread of a case, chronological (``discussions:read``, public for published cases)."""
    view = await uc.get_thread(session, actor, case_id, kind=kind, after=after, limit=limit)
    return ThreadOut(
        case=view.case,
        slow_mode_s=view.slow_mode_s,
        closed=view.closed,
        closed_until=view.closed_until,
        reason=view.reason,
        summary={"pending": view.pending, "handled": view.handled},
        messages=[MessageOut.of(m) for m in view.messages],
    )


@router.post("/v1/cases/{case_id}/discussion/messages", response_model=PostedOut, status_code=201)
async def post_message(
    case_id: CaseId, body: PostIn, actor: ActorDep, session: WriteSession
) -> PostedOut:
    """Post a message or a reply (``discussions:post``; slow mode and closure apply)."""
    row = await uc.post_message(session, actor, case_id, **body.model_dump())
    return PostedOut(
        id=str(row.public_id),
        kind=row.kind,
        created_at=row.created_at,
        response=row.response,
        post_author=row.post_author,
        team=row.team,
    )


@router.post("/v1/discussion/messages/{message_id}/hide", response_model=MessageStateOut)
async def hide_message(
    message_id: MessageId, body: ReasonIn, actor: ActorDep, session: WriteSession
) -> MessageStateOut:
    """Hide a message with a public reason (``discussions:moderate``)."""
    row = await uc.hide_message(session, actor, message_id, reason=body.reason)
    return _state(row)


@router.post("/v1/discussion/messages/{message_id}/restore", response_model=MessageStateOut)
async def restore_message(
    message_id: MessageId, body: RestoreIn, actor: ActorDep, session: WriteSession
) -> MessageStateOut:
    """Make a hidden message visible again (``discussions:moderate``)."""
    row = await uc.restore_message(session, actor, message_id)
    return _state(row)


@router.post("/v1/discussion/messages/{message_id}/response", response_model=MessageStateOut)
async def respond(
    message_id: MessageId, body: ResponseIn, actor: ActorDep, session: WriteSession
) -> MessageStateOut:
    """Answer an objection or correction request (``cases:respond``)."""
    row = await uc.respond(session, actor, message_id, decision=body.decision, text=body.text)
    return _state(row)


@router.post(
    "/v1/discussion/messages/{message_id}/transfer", response_model=TransferOut, status_code=201
)
async def transfer(
    message_id: MessageId, body: TransferIn, actor: ActorDep, session: WriteSession
) -> TransferOut:
    """Transfer a sourced element to the case as evidence (its author, or ``cases:review``)."""
    evidence = await uc.transfer_to_case(session, actor, message_id, **body.model_dump())
    return TransferOut(evidence_id=str(evidence.public_id), status=evidence.status)


@router.post(
    "/v1/discussion/messages/{message_id}/reports", response_model=ReportCreated, status_code=201
)
async def report(
    message_id: MessageId, body: ReportIn, actor: ActorDep, session: WriteSession
) -> ReportCreated:
    """Report a message to the moderators (signed-in, once per message)."""
    row = await uc.report_message(session, actor, message_id, reason=body.reason, note=body.note)
    return ReportCreated(id=str(row.public_id))


@router.get("/v1/discussion/reports", response_model=ReportList)
async def list_reports(
    actor: ActorDep,
    session: ReadSession,
    status: Annotated[Literal["open", "upheld", "dismissed"], Query()] = "open",
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> ReportList:
    """Reports to handle, oldest first (``discussions:moderate``)."""
    rows = await uc.list_reports(session, actor, status=status, limit=limit)
    return ReportList(items=[ReportOut.model_validate(r, from_attributes=True) for r in rows])


@router.post("/v1/discussion/reports/{report_id}", response_model=ReportClosed)
async def handle_report(
    report_id: ReportId, body: ReportDecisionIn, actor: ActorDep, session: WriteSession
) -> ReportClosed:
    """Uphold (hides the message) or dismiss a report (``discussions:moderate``)."""
    closed = await uc.handle_report(
        session, actor, report_id, decision=body.decision, reason=body.reason
    )
    return ReportClosed(closed=closed)


@router.put("/v1/cases/{case_id}/discussion/settings", response_model=SettingsOut)
async def update_settings(
    case_id: CaseId, body: SettingsIn, actor: ActorDep, session: WriteSession
) -> SettingsOut:
    """Slow mode and temporary closure of a thread (``discussions:moderate``)."""
    row = await uc.update_settings(session, actor, case_id, **body.model_dump())
    return SettingsOut(
        slow_mode_s=row.slow_mode_s,
        closed=dd.is_closed(row.closed_at, row.closed_until, datetime.now(UTC)),
        closed_until=row.closed_until,
        reason=row.reason,
    )
