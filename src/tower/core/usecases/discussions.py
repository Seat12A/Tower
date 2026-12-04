"""Case discussions: messages, replies, reactions, moderation, closure
(docs/discussions.md).

A message never changes a verdict: only evidence added to the case does.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from tower.core.domain import discussions as dd
from tower.core.domain import error_codes as ec
from tower.core.domain.discussions import MessageStatus
from tower.core.domain.errors import Conflict, InvalidInput, NotFound, Unauthenticated
from tower.core.domain.quotas import Quota
from tower.core.domain.security import Actor, Permission
from tower.core.events import outbox as events
from tower.core.models.auth import Account
from tower.core.models.cases import Case
from tower.core.models.discussions import CaseDiscussion, DiscussionMessage, DiscussionReaction
from tower.core.usecases import cases as case_uc
from tower.core.usecases import quotas
from tower.core.usecases.cases import CaseRef

AGGREGATE = "discussion_message"

__all__ = [
    "MessageView",
    "ReactionView",
    "ThreadView",
    "get_thread",
    "hide_message",
    "post_message",
    "react",
    "restore_message",
    "set_closed",
    "unreact",
]


@dataclass(frozen=True, slots=True)
class ReactionView:
    emoji: str
    count: int
    mine: bool


@dataclass(frozen=True, slots=True)
class MessageView:
    id: str
    parent_id: str | None
    body: str | None
    """Markdown; ``None`` for a hidden message (moderators still see it)."""
    lang: str
    ai_assisted: bool
    author_id: str | None
    author_name: str | None
    mentions: list[str]
    """Account ids mentioned (``<@id>``), as strings."""
    case_mentions: list[str]
    status: str
    moderation_reason: str | None
    created_at: datetime
    reactions: list[ReactionView] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class ThreadView:
    case: str
    closed: bool
    closed_until: datetime | None
    reason: str | None
    messages: list[MessageView]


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


def _closed(settings: CaseDiscussion | None, now: datetime) -> bool:
    return settings is not None and dd.is_closed(settings.closed_at, settings.closed_until, now)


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
        {
            "message_id": str(message.public_id),
            "case_id": str(case.public_id),
            "short_id": case.short_id,
            **extra,
        },
        aggregate_type=AGGREGATE,
        aggregate_id=str(message.public_id),
        actor=actor.label,
    )


async def _reactions(
    session: AsyncSession, message_ids: list[int], account_id: int | None
) -> dict[int, list[ReactionView]]:
    if not message_ids:
        return {}
    rows = (
        await session.execute(
            select(
                DiscussionReaction.message_id,
                DiscussionReaction.emoji,
                func.count(),
                func.bool_or(DiscussionReaction.account_id == (account_id or 0)),
                func.min(DiscussionReaction.created_at),
            )
            .where(DiscussionReaction.message_id.in_(message_ids))
            .group_by(DiscussionReaction.message_id, DiscussionReaction.emoji)
            .order_by(func.min(DiscussionReaction.created_at))
        )
    ).all()
    out: dict[int, list[ReactionView]] = defaultdict(list)
    for message_id, emoji, count, mine, _ in rows:
        out[message_id].append(ReactionView(emoji, int(count), bool(mine)))
    return out


# --- reading ---------------------------------------------------------------------------


async def get_thread(
    session: AsyncSession,
    actor: Actor,
    ref: CaseRef,
    *,
    after: str | None = None,
    limit: int = 50,
) -> ThreadView:
    """The thread of a case, chronological, with reactions."""
    actor.require(Permission.DISCUSSIONS_READ)
    case = await case_uc.get_case(session, actor, ref)
    moderator = actor.can(Permission.DISCUSSIONS_MODERATE)
    limit = max(1, min(limit, dd.PAGE_MAX))
    parent = DiscussionMessage.__table__.alias("parent")
    stmt = (
        select(DiscussionMessage, Account.display_name, parent.c.public_id)
        .outerjoin(Account, Account.id == DiscussionMessage.author_account_id)
        .outerjoin(parent, parent.c.id == DiscussionMessage.parent_id)
        .where(DiscussionMessage.case_id == case.id)
        .order_by(DiscussionMessage.id)
        .limit(limit)
    )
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
    reactions = await _reactions(session, [m.id for m, _, _ in rows], actor.account_id)
    messages = []
    for m, name, parent_public in rows:
        hidden = m.status == MessageStatus.HIDDEN.value and not moderator
        messages.append(
            MessageView(
                id=str(m.public_id),
                parent_id=None if parent_public is None else str(parent_public),
                body=None if hidden else m.body,
                lang=m.lang,
                ai_assisted=m.ai_assisted,
                author_id=None if m.author_account_id is None else str(m.author_account_id),
                author_name=name,
                mentions=[] if hidden else [str(a) for a in m.mention_account_ids],
                case_mentions=[] if hidden else list(m.case_mentions),
                status=m.status,
                moderation_reason=m.moderation_reason,
                created_at=m.created_at,
                reactions=[] if hidden else reactions.get(m.id, []),
            )
        )
    settings = await session.get(CaseDiscussion, case.id)
    closed = _closed(settings, _now())
    return ThreadView(
        case=case.short_id,
        closed=closed,
        closed_until=settings.closed_until if settings is not None and closed else None,
        reason=settings.reason if settings is not None and closed else None,
        messages=messages,
    )


# --- writing ---------------------------------------------------------------------------


async def post_message(
    session: AsyncSession,
    actor: Actor,
    ref: CaseRef,
    *,
    body: str,
    lang: str,
    parent_id: str | None = None,
    ai_assisted: bool = False,
) -> DiscussionMessage:
    """Post a Markdown message, or a reply. Mentions of people (``<@id>``) and cases
    (``<#short_id>``) that exist are recorded. A closed thread only accepts messages from
    moderators. Daily quota ``discussions.post``."""
    actor.require(Permission.DISCUSSIONS_POST)
    account_id = _require_person(actor)
    text = dd.clean_text(body, field="body", limit=dd.MAX_BODY) or ""
    language = dd.clean_lang(lang)
    case = await case_uc.get_case(session, actor, ref)
    if _closed(await session.get(CaseDiscussion, case.id), _now()) and not actor.can(
        Permission.DISCUSSIONS_MODERATE
    ):
        raise Conflict("The discussion is closed", code=ec.DSC_THREAD_CLOSED, case=case.short_id)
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
    mentioned = dd.account_mentions(text)
    if mentioned:
        found = set(
            await session.scalars(
                select(Account.id).where(Account.id.in_(mentioned), Account.status != "banned")
            )
        )
        mentioned = [a for a in mentioned if a in found]
    cited = dd.case_mentions(text)
    if cited:
        found_cases = set(
            await session.scalars(select(Case.short_id).where(Case.short_id.in_(cited)))
        )
        cited = [c for c in cited if c in found_cases]
    await quotas.consume(session, actor, Quota.DISCUSSIONS_POST)
    message = DiscussionMessage(
        case_id=case.id,
        # One level of thread: a reply to a reply hangs on the top-level message.
        parent_id=None if parent is None else (parent.parent_id or parent.id),
        body=text,
        lang=language,
        ai_assisted=ai_assisted,
        author_account_id=account_id,
        author_label=actor.label,
        mention_account_ids=mentioned,
        case_mentions=cited,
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
        mentions=[str(a) for a in mentioned],
        case_mentions=cited,
    )
    return message


async def react(
    session: AsyncSession, actor: Actor, message_id: str | uuid.UUID, emoji: str
) -> list[ReactionView]:
    """Add a reaction (idempotent). Reactions never order the thread nor weigh on the
    verdict. Returns the reactions of the message."""
    actor.require(Permission.DISCUSSIONS_POST)
    account_id = _require_person(actor)
    value = dd.clean_emoji(emoji)
    message, case = await _message(session, actor, message_id, lock=True)
    if message.status != MessageStatus.VISIBLE.value:
        raise NotFound("Discussion message not found", code=ec.DSC_NOT_FOUND)
    distinct = set(
        await session.scalars(
            select(DiscussionReaction.emoji).where(DiscussionReaction.message_id == message.id)
        )
    )
    if value not in distinct and len(distinct) >= dd.MAX_REACTIONS_PER_MESSAGE:
        raise Conflict("Too many distinct reactions", code=ec.DSC_TOO_MANY_REACTIONS)
    result = await session.execute(
        insert(DiscussionReaction)
        .values(message_id=message.id, account_id=account_id, emoji=value)
        .on_conflict_do_nothing()
    )
    if result.rowcount:  # type: ignore[attr-defined]
        await _publish(session, "discussion.reaction_added", message, case, actor, emoji=value)
    return (await _reactions(session, [message.id], account_id)).get(message.id, [])


async def unreact(
    session: AsyncSession, actor: Actor, message_id: str | uuid.UUID, emoji: str
) -> list[ReactionView]:
    """Remove one's own reaction (idempotent)."""
    account_id = _require_person(actor)
    value = emoji.strip()
    message, case = await _message(session, actor, message_id)
    result = await session.execute(
        delete(DiscussionReaction).where(
            DiscussionReaction.message_id == message.id,
            DiscussionReaction.account_id == account_id,
            DiscussionReaction.emoji == value,
        )
    )
    if result.rowcount:  # type: ignore[attr-defined]
        await _publish(session, "discussion.reaction_removed", message, case, actor, emoji=value)
    return (await _reactions(session, [message.id], account_id)).get(message.id, [])


async def hide_message(
    session: AsyncSession, actor: Actor, message_id: str | uuid.UUID, *, reason: str
) -> DiscussionMessage:
    """Hide a message with a public reason (``discussions:moderate``)."""
    actor.require(Permission.DISCUSSIONS_MODERATE)
    why = dd.clean_text(reason, field="reason", limit=dd.MAX_REASON) or ""
    message, case = await _message(session, actor, message_id, lock=True)
    if message.status == MessageStatus.HIDDEN.value:
        return message
    message.status = MessageStatus.HIDDEN.value
    message.moderation_reason = why
    message.moderated_by = actor.label
    message.moderated_at = _now()
    await session.flush()
    await _publish(session, "discussion.message_hidden", message, case, actor, reason=why)
    return message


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


async def set_closed(
    session: AsyncSession,
    actor: Actor,
    ref: CaseRef,
    *,
    closed: bool,
    until: datetime | None = None,
    reason: str | None = None,
) -> CaseDiscussion:
    """Close the discussion of a case (until reopened, or until ``until``, at most a
    year), or reopen it (``discussions:moderate``). Moderators still write in a closed
    thread."""
    actor.require(Permission.DISCUSSIONS_MODERATE)
    case = await case_uc.lock_case(session, actor, ref)
    why = dd.clean_text(reason, field="reason", limit=dd.MAX_REASON, required=False)
    now = _now()
    if (
        closed
        and until is not None
        and (until.tzinfo is None or not now < until <= now + dd.MAX_CLOSURE)
    ):
        raise InvalidInput(
            "The closure ends within a year", code=ec.DSC_BAD_SETTINGS, field="until"
        )
    settings = await session.get(CaseDiscussion, case.id)
    if settings is None:
        settings = CaseDiscussion(case_id=case.id, slow_mode_s=0, updated_by=actor.label)
        session.add(settings)
    settings.closed_at = now if closed else None
    settings.closed_until = until if closed else None
    settings.reason = why if closed else None
    settings.updated_by = actor.label
    settings.updated_at = now
    await session.flush()
    await events.publish(
        session,
        "discussion.closed" if closed else "discussion.reopened",
        {
            "case_id": str(case.public_id),
            "short_id": case.short_id,
            "until": None if settings.closed_until is None else settings.closed_until.isoformat(),
            "reason": settings.reason,
        },
        aggregate_type=case_uc.AGGREGATE,
        aggregate_id=str(case.public_id),
        actor=actor.label,
    )
    return settings
