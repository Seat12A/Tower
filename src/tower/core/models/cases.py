from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    FetchedValue,
    ForeignKey,
    Identity,
    Index,
    Integer,
    PrimaryKeyConstraint,
    SmallInteger,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy import (
    text as sa_text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from tower.core.db.base import Base
from tower.core.domain.cases import CURRENT_STATUSES, CaseKind
from tower.core.domain.factcheck.values import ContextNeed
from tower.core.domain.methodology import (
    VERDICTS,
    Certainty,
    ContributionStatus,
    CorrectionKind,
    EvidenceSide,
    ReviewVerdict,
    Risk,
    SourceRank,
)
from tower.core.models._helpers import check_in

_TEXT_ARRAY = ARRAY(Text)
_EMPTY_ARRAY = sa_text("'{}'::text[]")
_EMPTY_JSON = sa_text("'{}'::jsonb")


def _public_id() -> Mapped[uuid.UUID]:
    return mapped_column(
        UUID(as_uuid=True), unique=True, server_default=sa_text("gen_random_uuid()")
    )


class Case(Base):
    """Verification or moderation case concerning an X post."""

    __tablename__ = "cases"
    __table_args__ = (
        check_in("kind", CaseKind, "kind"),
        check_in("status", CURRENT_STATUSES, "status"),
        check_in("risk", Risk, "risk"),
        CheckConstraint("request_count >= 0", name="request_count"),
        CheckConstraint("reach IS NULL OR reach >= 0", name="reach"),
        Index("ix_cases_status_kind_created", "status", "kind", "created_at"),
        CheckConstraint("short_id ~ '^[0-9a-f]{8,32}$'", name="short_id_hex"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    public_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), unique=True, server_default=sa_text("gen_random_uuid()")
    )
    short_id: Mapped[str] = mapped_column(Text, unique=True, server_default=FetchedValue())
    """Identifier shown everywhere (links in posts, site, bot): the first 8 hex digits of
    ``public_id``, one more per collision. Set once by the ``cases_short_id`` trigger."""
    kind: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    x_post_id: Mapped[int | None] = mapped_column(BigInteger, index=True)
    content_id: Mapped[int | None] = mapped_column(
        ForeignKey("content_items.id", ondelete="SET NULL"), index=True
    )
    """Content the case is about (any platform); ``x_post_id`` is kept for X."""
    title: Mapped[str | None] = mapped_column(Text)
    priority: Mapped[int] = mapped_column(SmallInteger, server_default=sa_text("0"))
    assigned_to: Mapped[int | None] = mapped_column(BigInteger)
    """Discord ID of the verifier who took the case for review."""
    published_url: Mapped[str | None] = mapped_column(Text)
    discord_thread_id: Mapped[int | None] = mapped_column(BigInteger)
    """Discord forum post (thread) showing the case; set by intercom."""
    verdict_id: Mapped[int | None] = mapped_column(
        ForeignKey("verdicts.id", ondelete="SET NULL"), unique=True
    )
    """Draft verdict this case was opened for (fact-check). A claim group can hold several
    cases over time: the draft is always tied to its own case, never to the group's latest."""
    opened_by: Mapped[str] = mapped_column(Text)
    request_count: Mapped[int] = mapped_column(Integer, server_default=sa_text("1"))
    """Distinct requesters (``case_requests``): a queue criterion, blind to the author."""
    reach: Mapped[int | None] = mapped_column(BigInteger)
    """Audience of the content (views or followers), a queue criterion."""
    risk: Mapped[str] = mapped_column(Text, server_default=sa_text("'none'"))
    investigator_id: Mapped[int | None] = mapped_column(
        ForeignKey("accounts.id", ondelete="SET NULL"), index=True
    )
    """Account instructing the case (status ``investigating`` onwards)."""
    version: Mapped[int] = mapped_column(server_default=sa_text("1"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())

    __mapper_args__ = {"version_id_col": version}  # noqa: RUF012


CASE_EVENT_KINDS = (
    "transition",
    "framing",
    "evidence",
    "note",
    "verdict",
    "review",
    "correction",
    "queue",
    "request",
    "ai_request",
)


class CaseEvent(Base):
    """Immutable history of a case: transitions and every step of the instruction
    (``kind``). ``from_status``/``to_status`` are equal outside transitions."""

    __tablename__ = "case_events"
    __table_args__ = (check_in("kind", CASE_EVENT_KINDS, "kind"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id", ondelete="RESTRICT"), index=True)
    from_status: Mapped[str | None] = mapped_column(Text)
    to_status: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(Text, server_default=sa_text("'transition'"))
    actor: Mapped[str] = mapped_column(Text)
    reason: Mapped[str | None] = mapped_column(Text)
    data: Mapped[dict[str, Any]] = mapped_column(server_default=sa_text("'{}'::jsonb"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class CaseRequest(Base):
    """One row per distinct requester of a case (the request count)."""

    __tablename__ = "case_requests"
    __table_args__ = (PrimaryKeyConstraint("case_id", "requester"),)

    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"))
    requester: Mapped[str] = mapped_column(Text)
    """Actor label without the channel (``account:12``)."""
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class CaseInstruction(Base):
    """Framing of a case (steps 1, 2 and 4), written before any research."""

    __tablename__ = "case_instructions"

    case_id: Mapped[int] = mapped_column(
        ForeignKey("cases.id", ondelete="CASCADE"), primary_key=True
    )
    neutral_claim: Mapped[str] = mapped_column(Text)
    true_if: Mapped[str] = mapped_column(Text)
    false_if: Mapped[str] = mapped_column(Text)
    intuition: Mapped[str] = mapped_column(Text)
    hypotheses: Mapped[list[str]] = mapped_column(_TEXT_ARRAY, server_default=_EMPTY_ARRAY)
    framed_by: Mapped[str] = mapped_column(Text)
    research_started_at: Mapped[datetime | None] = mapped_column()
    """First evidence added: from then on, a framing change needs a reason (traced)."""
    revisions: Mapped[int] = mapped_column(Integer, server_default=sa_text("0"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())


class CaseEvidence(Base):
    """An element for or against the claim, with its source weighed (step 5). Added by
    the investigator (accepted at once) or contributed (``proposed`` until decided)."""

    __tablename__ = "case_evidence"
    __table_args__ = (
        check_in("side", EvidenceSide, "side"),
        check_in("source_rank", SourceRank, "source_rank"),
        check_in("status", ContributionStatus, "status"),
        Index("ix_case_evidence_case", "case_id", "id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    public_id: Mapped[uuid.UUID] = _public_id()
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"))
    side: Mapped[str] = mapped_column(Text)
    summary: Mapped[str] = mapped_column(Text)
    url: Mapped[str | None] = mapped_column(Text)
    quote: Mapped[str | None] = mapped_column(Text)
    source_rank: Mapped[str] = mapped_column(Text)
    origin: Mapped[str] = mapped_column(Text, server_default=sa_text("''"))
    """Independence key (default: URL host). Same origin = one source."""
    competent: Mapped[bool] = mapped_column(Boolean, server_default=sa_text("true"))
    stakeholder: Mapped[bool] = mapped_column(Boolean, server_default=sa_text("false"))
    discriminating: Mapped[bool] = mapped_column(Boolean, server_default=sa_text("true"))
    """Eliminates at least one hypothesis (an element compatible with all proves nothing)."""
    source_date: Mapped[date | None] = mapped_column(Date)
    ai_assisted: Mapped[bool] = mapped_column(Boolean, server_default=sa_text("false"))
    conflict_of_interest: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    contributed_by: Mapped[str] = mapped_column(Text)
    contributor_account_id: Mapped[int | None] = mapped_column(
        ForeignKey("accounts.id", ondelete="SET NULL")
    )
    decided_by: Mapped[str | None] = mapped_column(Text)
    decision_reason: Mapped[str | None] = mapped_column(Text)
    decided_at: Mapped[datetime | None] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class CaseNoteProposal(Base):
    """A proposed note from a contributor (``cases:contribute``)."""

    __tablename__ = "case_note_proposals"
    __table_args__ = (
        check_in("status", ContributionStatus, "status"),
        Index("ix_case_note_proposals_case", "case_id", "id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    public_id: Mapped[uuid.UUID] = _public_id()
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"))
    text: Mapped[str] = mapped_column(Text)
    lang: Mapped[str] = mapped_column(Text)
    links: Mapped[list[str]] = mapped_column(_TEXT_ARRAY, server_default=_EMPTY_ARRAY)
    ai_assisted: Mapped[bool] = mapped_column(Boolean, server_default=sa_text("false"))
    conflict_of_interest: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    contributed_by: Mapped[str] = mapped_column(Text)
    contributor_account_id: Mapped[int | None] = mapped_column(
        ForeignKey("accounts.id", ondelete="SET NULL")
    )
    decided_by: Mapped[str | None] = mapped_column(Text)
    decision_reason: Mapped[str | None] = mapped_column(Text)
    decided_at: Mapped[datetime | None] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


CASE_VERDICT_STATUSES = ("draft", "submitted", "published", "superseded")


class CaseVerdict(Base):
    """A version of the case verdict. ``draft`` (investigator writing) -> ``submitted``
    (in review) -> ``published`` (validated by an editor); a correction publishes a new
    version and supersedes the previous one (history kept, public correction log)."""

    __tablename__ = "case_verdicts"
    __table_args__ = (
        UniqueConstraint("case_id", "version"),
        check_in("veracity", [v.value for v in VERDICTS], "veracity"),
        check_in("context_need", ContextNeed, "context_need"),
        check_in("certainty", Certainty, "certainty"),
        check_in("status", CASE_VERDICT_STATUSES, "status"),
        check_in("correction_kind", CorrectionKind, "correction_kind"),
        CheckConstraint(
            "(correction_of_id IS NULL) = (correction_kind IS NULL)", name="correction_pair"
        ),
        Index(
            "uq_case_verdicts_open",
            "case_id",
            unique=True,
            postgresql_where=sa_text("status IN ('draft', 'submitted')"),
        ),
        Index(
            "uq_case_verdicts_published",
            "case_id",
            unique=True,
            postgresql_where=sa_text("status = 'published'"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    public_id: Mapped[uuid.UUID] = _public_id()
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"))
    version: Mapped[int] = mapped_column(Integer)
    veracity: Mapped[str] = mapped_column(Text)
    context_need: Mapped[str] = mapped_column(Text)
    context_types: Mapped[list[str]] = mapped_column(_TEXT_ARRAY, server_default=_EMPTY_ARRAY)
    note: Mapped[str] = mapped_column(Text)
    note_lang: Mapped[str] = mapped_column(Text)
    links: Mapped[list[str]] = mapped_column(_TEXT_ARRAY, server_default=_EMPTY_ARRAY)
    fact_sheet: Mapped[str | None] = mapped_column(Text)
    would_change: Mapped[str] = mapped_column(Text)
    certainty: Mapped[str] = mapped_column(Text)
    orientation: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=_EMPTY_JSON)
    """The six tests checked by the writer (``OrientationTest`` -> bool)."""
    orientation_notes: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=_EMPTY_JSON)
    """Short written answer of the writer to each orientation test (test -> text)."""
    status: Mapped[str] = mapped_column(Text)
    drafted_by: Mapped[str] = mapped_column(Text)
    drafter_account_id: Mapped[int | None] = mapped_column(
        ForeignKey("accounts.id", ondelete="SET NULL")
    )
    submitted_at: Mapped[datetime | None] = mapped_column()
    validated_by: Mapped[str | None] = mapped_column(Text)
    published_at: Mapped[datetime | None] = mapped_column()
    correction_of_id: Mapped[int | None] = mapped_column(
        ForeignKey("case_verdicts.id", ondelete="SET NULL")
    )
    correction_kind: Mapped[str | None] = mapped_column(Text)
    correction_reason: Mapped[str | None] = mapped_column(Text)
    verdict_id: Mapped[int | None] = mapped_column(ForeignKey("verdicts.id", ondelete="SET NULL"))
    """Pipeline verdict activated for the claim group at publication (public API)."""
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())


class CaseReview(Base):
    """A review of a submitted verdict: the six tests verified, the best objection
    written (test 6), approve or request changes. The reviewer is never the writer."""

    __tablename__ = "case_reviews"
    __table_args__ = (
        check_in("decision", ReviewVerdict, "decision"),
        Index("ix_case_reviews_verdict", "case_verdict_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), index=True)
    case_verdict_id: Mapped[int] = mapped_column(ForeignKey("case_verdicts.id", ondelete="CASCADE"))
    reviewer: Mapped[str] = mapped_column(Text)
    reviewer_account_id: Mapped[int | None] = mapped_column(
        ForeignKey("accounts.id", ondelete="SET NULL")
    )
    decision: Mapped[str] = mapped_column(Text)
    best_objection: Mapped[str] = mapped_column(Text)
    objection_answer: Mapped[str | None] = mapped_column(Text)
    """Why the objection changes nothing, or how the note integrates it."""
    orientation: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=_EMPTY_JSON)
    premortem: Mapped[str | None] = mapped_column(Text)
    comment: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
