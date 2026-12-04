"""Case discussions: one thread per case, typed messages, reports (docs/discussions.md)."""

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
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from tower.core.db.base import Base
from tower.core.domain.discussions import (
    MessageKind,
    MessageStatus,
    ReportReason,
    ReportStatus,
    ResponseDecision,
)
from tower.core.models._helpers import check_in


def _public_id() -> Mapped[uuid.UUID]:
    return mapped_column(
        UUID(as_uuid=True), unique=True, server_default=sa_text("gen_random_uuid()")
    )


class CaseDiscussion(Base):
    """Settings of a case thread (a row only once a moderator changed them)."""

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
    """A typed message. Replies hang on a top-level message (one level of thread)."""

    __tablename__ = "discussion_messages"
    __table_args__ = (
        check_in("kind", MessageKind, "kind"),
        check_in("status", MessageStatus, "status"),
        CheckConstraint(
            "response IS NULL OR response IN "
            + "("
            + ", ".join(f"'{d.value}'" for d in ResponseDecision)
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
    kind: Mapped[str] = mapped_column(Text)
    body: Mapped[str] = mapped_column(Text)
    lang: Mapped[str] = mapped_column(Text)
    source_url: Mapped[str | None] = mapped_column(Text)
    ai_assisted: Mapped[bool] = mapped_column(Boolean, server_default=sa_text("false"))
    author_account_id: Mapped[int | None] = mapped_column(
        ForeignKey("accounts.id", ondelete="SET NULL")
    )
    author_label: Mapped[str] = mapped_column(Text)
    post_author: Mapped[bool] = mapped_column(Boolean, server_default=sa_text("false"))
    """Right of reply: written by the author of the case post (verified linked X account)."""
    team: Mapped[bool] = mapped_column(Boolean, server_default=sa_text("false"))
    """Written by a team member (``cases:respond``) at the time of writing."""
    status: Mapped[str] = mapped_column(Text, server_default=sa_text("'visible'"))
    moderation_reason: Mapped[str | None] = mapped_column(Text)
    moderated_by: Mapped[str | None] = mapped_column(Text)
    moderated_at: Mapped[datetime | None] = mapped_column()
    response: Mapped[str | None] = mapped_column(Text)
    """``pending`` / ``accepted`` / ``rejected`` for objections and correction requests."""
    response_text: Mapped[str | None] = mapped_column(Text)
    responded_by: Mapped[str | None] = mapped_column(Text)
    responded_at: Mapped[datetime | None] = mapped_column()
    evidence_id: Mapped[int | None] = mapped_column(
        ForeignKey("case_evidence.id", ondelete="SET NULL")
    )
    """Evidence created when the message was transferred to the case."""
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class DiscussionReport(Base):
    """A report of a message by a signed-in person, handled by a moderator."""

    __tablename__ = "discussion_reports"
    __table_args__ = (
        check_in("reason", ReportReason, "reason"),
        check_in("status", ReportStatus, "status"),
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
