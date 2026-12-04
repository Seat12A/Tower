"""Case discussions: one thread per case, messages, replies, reactions
(docs/discussions.md).

Deprecated (expand/contract, dropped by a later migration, never read nor written):
``case_discussions.slow_mode_s``, the typed-message columns of ``discussion_messages``
(``kind`` keeps a default), and ``discussion_reports``."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    ForeignKey,
    Identity,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy import text as sa_text
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column

from tower.core.db.base import Base
from tower.core.domain.discussions import MessageStatus
from tower.core.models._helpers import check_in

_KINDS = ("question", "refutes", "supports", "method_objection", "correction_request", "comment")
_RESPONSES = ("pending", "accepted", "rejected")


def _public_id() -> Mapped[uuid.UUID]:
    return mapped_column(
        UUID(as_uuid=True), unique=True, server_default=sa_text("gen_random_uuid()")
    )


class CaseDiscussion(Base):
    """Closure of a case thread (a row only once a moderator closed it).
    ``slow_mode_s`` is deprecated."""

    __tablename__ = "case_discussions"
    __table_args__ = (CheckConstraint("slow_mode_s BETWEEN 0 AND 3600", name="slow_mode"),)

    case_id: Mapped[int] = mapped_column(
        ForeignKey("cases.id", ondelete="CASCADE"), primary_key=True
    )
    slow_mode_s: Mapped[int] = mapped_column(Integer, server_default=sa_text("0"))
    closed_at: Mapped[datetime | None] = mapped_column()
    closed_until: Mapped[datetime | None] = mapped_column()
    reason: Mapped[str | None] = mapped_column(Text)
    updated_by: Mapped[str] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())


class DiscussionMessage(Base):
    """A Markdown message. Replies hang on a top-level message (one level of thread)."""

    __tablename__ = "discussion_messages"
    __table_args__ = (
        check_in("kind", _KINDS, "kind"),
        check_in("status", MessageStatus, "status"),
        CheckConstraint(
            "response IS NULL OR response IN "
            + "("
            + ", ".join(f"'{d}'" for d in _RESPONSES)
            + ")",
            name="response",
        ),
        Index("ix_discussion_messages_case", "case_id", "id"),
        Index("ix_discussion_messages_author", "author_account_id", "created_at"),
        Index(
            "ix_discussion_messages_pending",
            "case_id",
            postgresql_where=sa_text("response = 'pending'"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    public_id: Mapped[uuid.UUID] = _public_id()
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"))
    parent_id: Mapped[int | None] = mapped_column(
        ForeignKey("discussion_messages.id", ondelete="CASCADE")
    )
    kind: Mapped[str] = mapped_column(Text, server_default=sa_text("'comment'"))
    """Deprecated (typed messages removed)."""
    body: Mapped[str] = mapped_column(Text)
    lang: Mapped[str] = mapped_column(Text)
    source_url: Mapped[str | None] = mapped_column(Text)
    ai_assisted: Mapped[bool] = mapped_column(Boolean, server_default=sa_text("false"))
    author_account_id: Mapped[int | None] = mapped_column(
        ForeignKey("accounts.id", ondelete="SET NULL")
    )
    author_label: Mapped[str] = mapped_column(Text)
    post_author: Mapped[bool] = mapped_column(Boolean, server_default=sa_text("false"))
    """Deprecated."""
    team: Mapped[bool] = mapped_column(Boolean, server_default=sa_text("false"))
    """Deprecated."""
    mention_account_ids: Mapped[list[int]] = mapped_column(
        ARRAY(BigInteger), server_default=sa_text("'{}'")
    )
    """People mentioned (``<@id>``) that exist."""
    case_mentions: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=sa_text("'{}'"))
    """Case short ids mentioned (``<#short_id>``) that exist."""
    status: Mapped[str] = mapped_column(Text, server_default=sa_text("'visible'"))
    moderation_reason: Mapped[str | None] = mapped_column(Text)
    moderated_by: Mapped[str | None] = mapped_column(Text)
    moderated_at: Mapped[datetime | None] = mapped_column()
    response: Mapped[str | None] = mapped_column(Text)
    """Deprecated, with ``response_text``, ``responded_by``, ``responded_at``."""
    response_text: Mapped[str | None] = mapped_column(Text)
    responded_by: Mapped[str | None] = mapped_column(Text)
    responded_at: Mapped[datetime | None] = mapped_column()
    evidence_id: Mapped[int | None] = mapped_column(
        ForeignKey("case_evidence.id", ondelete="SET NULL")
    )
    """Deprecated."""
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class DiscussionReport(Base):
    """Deprecated (reports removed): dropped by a later migration."""

    __tablename__ = "discussion_reports"
    __table_args__ = (
        check_in("reason", ("attack", "off_topic", "spam", "camp_call", "other"), "reason"),
        check_in("status", ("open", "upheld", "dismissed"), "status"),
        UniqueConstraint("message_id", "reporter_account_id"),
        Index(
            "ix_discussion_reports_open", "created_at", postgresql_where=sa_text("status = 'open'")
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    public_id: Mapped[uuid.UUID] = _public_id()
    message_id: Mapped[int] = mapped_column(
        ForeignKey("discussion_messages.id", ondelete="CASCADE")
    )
    reporter_account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"))
    reason: Mapped[str] = mapped_column(Text)
    note: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default=sa_text("'open'"))
    handled_by: Mapped[str | None] = mapped_column(Text)
    handled_at: Mapped[datetime | None] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class DiscussionReaction(Base):
    """A reaction (emoji) of a person to a message; one row per person and emoji."""

    __tablename__ = "discussion_reactions"
    __table_args__ = (Index("ix_discussion_reactions_account", "account_id"),)

    message_id: Mapped[int] = mapped_column(
        ForeignKey("discussion_messages.id", ondelete="CASCADE"), primary_key=True
    )
    account_id: Mapped[int] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True
    )
    emoji: Mapped[str] = mapped_column(Text, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
