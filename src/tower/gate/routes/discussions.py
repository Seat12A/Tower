"""Case discussions: Markdown messages, replies, reactions, moderation and closure."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Path, Query
from pydantic import ConfigDict, Field

from tower.core.domain import discussions as dd
from tower.core.models.discussions import DiscussionMessage
from tower.core.usecases import discussions as uc
from tower.gate.api_model import ApiModel
from tower.gate.deps import ActorDep, ReadSession, WriteSession
from tower.gate.schemas import CaseId

router = APIRouter(tags=["discussions"])

MessageId = Annotated[uuid.UUID, Path(description="Id of the discussion message")]
Emoji = Annotated[str, Path(max_length=64, description="Emoji or :shortcode: (URL-encoded)")]


class ReactionOut(ApiModel):
    emoji: str
    count: int
    mine: bool
    """The caller reacted with this emoji."""

    @classmethod
    def of(cls, r: uc.ReactionView) -> ReactionOut:
        return cls(emoji=r.emoji, count=r.count, mine=r.mine)


class MessageOut(ApiModel):
    id: str
    parent_id: str | None
    body: str | None
    """Markdown; ``null`` when hidden (moderators still read it)."""
    lang: str
    ai_assisted: bool
    author_id: str | None
    author_name: str | None
    mentions: list[str]
    """Account ids mentioned with ``<@id>``."""
    case_mentions: list[str]
    """Case short ids mentioned with ``<#short_id>``."""
    status: str
    moderation_reason: str | None
    reactions: list[ReactionOut]
    created_at: datetime

    @classmethod
    def of(cls, m: uc.MessageView) -> MessageOut:
        return cls(
            id=m.id,
            parent_id=m.parent_id,
            body=m.body,
            lang=m.lang,
            ai_assisted=m.ai_assisted,
            author_id=m.author_id,
            author_name=m.author_name,
            mentions=m.mentions,
            case_mentions=m.case_mentions,
            status=m.status,
            moderation_reason=m.moderation_reason,
            reactions=[ReactionOut.of(r) for r in m.reactions],
            created_at=m.created_at,
        )


class ThreadOut(ApiModel):
    case: str
    closed: bool
    closed_until: datetime | None
    reason: str | None
    messages: list[MessageOut]


class PostIn(ApiModel):
    model_config = ConfigDict(extra="forbid")
    body: str = Field(max_length=dd.MAX_BODY * 2)
    lang: str = Field(max_length=8)
    parent_id: str | None = Field(default=None, max_length=36)
    ai_assisted: bool = False


class PostedOut(ApiModel):
    id: str
    parent_id: str | None
    mentions: list[str]
    case_mentions: list[str]
    created_at: datetime


class ReasonIn(ApiModel):
    model_config = ConfigDict(extra="forbid")
    reason: str = Field(max_length=dd.MAX_REASON * 2)


class MessageStateOut(ApiModel):
    id: str
    status: str
    moderation_reason: str | None

    @classmethod
    def of(cls, row: DiscussionMessage) -> MessageStateOut:
        return cls(
            id=str(row.public_id), status=row.status, moderation_reason=row.moderation_reason
        )


class ClosureIn(ApiModel):
    model_config = ConfigDict(extra="forbid")
    closed: bool
    until: datetime | None = None
    """End of the closure (at most a year); ``null``: until reopened."""
    reason: str | None = Field(default=None, max_length=dd.MAX_REASON * 2)


class ClosureOut(ApiModel):
    closed: bool
    until: datetime | None
    reason: str | None


@router.get("/v1/cases/{case_id}/discussion", response_model=ThreadOut)
async def get_discussion(
    case_id: CaseId,
    actor: ActorDep,
    session: ReadSession,
    after: Annotated[str | None, Query(max_length=64)] = None,
    limit: Annotated[int, Query(ge=1, le=dd.PAGE_MAX)] = 50,
) -> ThreadOut:
    """Thread of a case, chronological (``discussions:read`` and the case readable)."""
    view = await uc.get_thread(session, actor, case_id, after=after, limit=limit)
    return ThreadOut(
        case=view.case,
        closed=view.closed,
        closed_until=view.closed_until,
        reason=view.reason,
        messages=[MessageOut.of(m) for m in view.messages],
    )


@router.post("/v1/cases/{case_id}/discussion/messages", response_model=PostedOut, status_code=201)
async def post_message(
    case_id: CaseId, body: PostIn, actor: ActorDep, session: WriteSession
) -> PostedOut:
    """Post a Markdown message or a reply (``discussions:post``; refused when closed)."""
    row = await uc.post_message(session, actor, case_id, **body.model_dump())
    return PostedOut(
        id=str(row.public_id),
        parent_id=body.parent_id if row.parent_id is not None else None,
        mentions=[str(a) for a in row.mention_account_ids],
        case_mentions=list(row.case_mentions),
        created_at=row.created_at,
    )


@router.put(
    "/v1/discussion/messages/{message_id}/reactions/{emoji}", response_model=list[ReactionOut]
)
async def add_reaction(
    message_id: MessageId, emoji: Emoji, actor: ActorDep, session: WriteSession
) -> list[ReactionOut]:
    """React to a message (``discussions:post``; idempotent)."""
    return [ReactionOut.of(r) for r in await uc.react(session, actor, message_id, emoji)]


@router.delete(
    "/v1/discussion/messages/{message_id}/reactions/{emoji}", response_model=list[ReactionOut]
)
async def remove_reaction(
    message_id: MessageId, emoji: Emoji, actor: ActorDep, session: WriteSession
) -> list[ReactionOut]:
    """Remove one's own reaction (idempotent)."""
    return [ReactionOut.of(r) for r in await uc.unreact(session, actor, message_id, emoji)]


@router.post("/v1/discussion/messages/{message_id}/hide", response_model=MessageStateOut)
async def hide_message(
    message_id: MessageId, body: ReasonIn, actor: ActorDep, session: WriteSession
) -> MessageStateOut:
    """Hide a message with a public reason (``discussions:moderate``)."""
    return MessageStateOut.of(await uc.hide_message(session, actor, message_id, reason=body.reason))


@router.post("/v1/discussion/messages/{message_id}/restore", response_model=MessageStateOut)
async def restore_message(
    message_id: MessageId, actor: ActorDep, session: WriteSession
) -> MessageStateOut:
    """Show a hidden message again (``discussions:moderate``)."""
    return MessageStateOut.of(await uc.restore_message(session, actor, message_id))


@router.put("/v1/cases/{case_id}/discussion/closure", response_model=ClosureOut)
async def set_closure(
    case_id: CaseId, body: ClosureIn, actor: ActorDep, session: WriteSession
) -> ClosureOut:
    """Close or reopen the discussion of a case (``discussions:moderate``)."""
    row = await uc.set_closed(session, actor, case_id, **body.model_dump())
    return ClosureOut(
        closed=dd.is_closed(row.closed_at, row.closed_until, datetime.now(UTC)),
        until=row.closed_until,
        reason=row.reason,
    )
