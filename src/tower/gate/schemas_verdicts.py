"""Schemas of the case verdict, review, correction and fact-check status routes."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import ConfigDict, Field

from tower.core.models.cases import CaseReview, CaseVerdict
from tower.gate.api_model import ApiModel


class VerdictIn(ApiModel):
    model_config = ConfigDict(extra="forbid")

    veracity: str = Field(description="true, misleading, false or unverifiable.")
    context_need: str = Field(description="none, useful or necessary.")
    context_types: list[str] = Field(default_factory=list, max_length=12)
    note: str = Field(max_length=4000)
    note_lang: str = Field(min_length=2, max_length=2)
    links: list[str] = Field(default_factory=list, max_length=10)
    fact_sheet: str | None = Field(default=None, max_length=20000)
    would_change: str = Field(max_length=4000)
    certainty: str = Field(description="established, very_likely, likely or uncertain.")
    orientation: dict[str, bool] = Field(default_factory=dict)


class SubmitIn(ApiModel):
    model_config = ConfigDict(extra="forbid")

    reason: str | None = Field(default=None, max_length=2000)


class ReviewIn(ApiModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["approve", "request_changes"]
    best_objection: str = Field(max_length=4000)
    objection_answer: str | None = Field(default=None, max_length=4000)
    orientation: dict[str, bool] = Field(default_factory=dict)
    premortem: str | None = Field(default=None, max_length=4000)
    comment: str | None = Field(default=None, max_length=4000)


class ValidateIn(ApiModel):
    model_config = ConfigDict(extra="forbid")

    reason: str | None = Field(default=None, max_length=2000)


class CorrectionIn(VerdictIn):
    kind: Literal["clarification", "substantive", "verdict_change"]
    reason: str = Field(max_length=4000)


class VerdictOut(ApiModel):
    """A version of the case verdict. Writer and validator identities are only given to
    ``cases:review`` holders."""

    public_id: uuid.UUID
    version: int
    status: str
    veracity: str
    context_need: str
    context_types: list[str]
    note: str
    note_lang: str
    links: list[str]
    fact_sheet: str | None
    would_change: str
    certainty: str
    published_at: datetime | None
    correction_kind: str | None
    correction_reason: str | None
    orientation: dict[str, bool] | None = None
    drafted_by: str | None = None
    validated_by: str | None = None
    submitted_at: datetime | None = None

    @classmethod
    def of(cls, row: CaseVerdict, *, team: bool) -> VerdictOut:
        return cls(
            public_id=row.public_id,
            version=row.version,
            status=row.status,
            veracity=row.veracity,
            context_need=row.context_need,
            context_types=list(row.context_types or []),
            note=row.note,
            note_lang=row.note_lang,
            links=list(row.links or []),
            fact_sheet=row.fact_sheet,
            would_change=row.would_change,
            certainty=row.certainty,
            published_at=row.published_at,
            correction_kind=row.correction_kind,
            correction_reason=row.correction_reason,
            orientation=dict(row.orientation or {}) if team else None,
            drafted_by=row.drafted_by if team else None,
            validated_by=row.validated_by if team else None,
            submitted_at=row.submitted_at if team else None,
        )


class ReviewOut(ApiModel):
    decision: str
    reviewer: str
    best_objection: str
    objection_answer: str | None
    orientation: dict[str, bool]
    premortem: str | None
    comment: str | None
    premortem_suggested: bool
    created_at: datetime

    @classmethod
    def of(cls, row: CaseReview, *, premortem_suggested: bool) -> ReviewOut:
        return cls(
            decision=row.decision,
            reviewer=row.reviewer,
            best_objection=row.best_objection,
            objection_answer=row.objection_answer,
            orientation=dict(row.orientation or {}),
            premortem=row.premortem,
            comment=row.comment,
            premortem_suggested=premortem_suggested,
            created_at=row.created_at,
        )


class VerdictViewOut(ApiModel):
    case: str
    """Short id of the case."""
    published: VerdictOut | None
    open: VerdictOut | None = None
    """Draft or submitted verdict, ``cases:review`` holders only."""
    reviews: list[ReviewOut] = Field(default_factory=list)
    premortem_suggested: bool
    under_investigation: bool
    """Banner « En instruction, pas un verdict »: nothing is validated yet."""


class CorrectionOut(ApiModel):
    id: uuid.UUID
    case: str
    version: int
    kind: str
    reason: str
    previous_veracity: str
    veracity: str
    date: datetime | None


class FactcheckStatusOut(ApiModel):
    status: Literal["unverified", "in_progress", "verified"]
    case: str | None
    veracity: str | None
