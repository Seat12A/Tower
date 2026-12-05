"""Schemas of the case verdict, review, correction and fact-check status routes."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import ConfigDict, Field, JsonValue

from tower.core.domain.factcheck.checks import NOTE_MAX_CHARS
from tower.core.domain.factcheck.values import ContextNeed, ContextType
from tower.core.domain.methodology import (
    CERTAINTY_HELP,
    CONTEXT_TYPE_HELP,
    ORIENTATION_HELP,
    VERDICTS,
    WOULD_CHANGE_MIN,
    Certainty,
    OrientationTest,
)
from tower.core.models.cases import CaseReview, CaseVerdict
from tower.gate.api_model import ApiModel

_VERACITY: list[JsonValue] = [v.value for v in VERDICTS]
_CONTEXT_NEED: list[JsonValue] = [n.value for n in ContextNeed]
_CONTEXT_TYPES: list[JsonValue] = [t.value for t in ContextType]
_CERTAINTY: list[JsonValue] = [c.value for c in Certainty]
_ORIENTATION: list[JsonValue] = [t.value for t in OrientationTest]


class VerdictIn(ApiModel):
    """A case verdict. Closed values are listed as ``enum``; the methodology rules
    (coherence of verdict and context level, mechanism of a misleading verdict) are
    checked together and every problem is returned in ``details.problems``."""

    model_config = ConfigDict(extra="forbid")

    veracity: str = Field(
        description="Exact (true), Misleading, False or Unverifiable.",
        json_schema_extra={"enum": _VERACITY},
    )
    context_need: str = Field(
        description="Context level. Allowed by verdict: true → none or useful; misleading → "
        "necessary; false → any; unverifiable → useful or necessary.",
        json_schema_extra={"enum": _CONTEXT_NEED},
    )
    context_types: list[str] = Field(
        default_factory=list,
        max_length=12,
        description="Mechanisms, required unless context_need is none: "
        + "; ".join(f"{t.value}: {h}" for t, h in CONTEXT_TYPE_HELP.items())
        + ".",
        json_schema_extra={"items": {"type": "string", "enum": _CONTEXT_TYPES}},
    )
    note: str = Field(
        max_length=4000, description=f"The public note, {NOTE_MAX_CHARS} characters at most."
    )
    note_lang: str = Field(min_length=2, max_length=2)
    links: list[str] = Field(default_factory=list, max_length=10)
    fact_sheet: str | None = Field(default=None, max_length=20000)
    would_change: str = Field(
        max_length=4000,
        description=f"What would change this verdict ({WOULD_CHANGE_MIN} characters at least).",
    )
    certainty: str = Field(
        description="Fixed uncertainty vocabulary: "
        + "; ".join(f"{c.value}: {h}" for c, h in CERTAINTY_HELP.items())
        + ".",
        json_schema_extra={"enum": _CERTAINTY},
    )
    orientation: dict[str, bool] = Field(
        default_factory=dict,
        description="The six orientation tests, all true before submission: "
        + " ".join(f"{t.value}: {h}" for t, h in ORIENTATION_HELP.items()),
        json_schema_extra={"propertyNames": {"enum": _ORIENTATION}},
    )
    orientation_notes: dict[str, str] = Field(
        default_factory=dict,
        description="Short written answer to each orientation test (1000 characters at "
        "most each); check_verdict_readiness warns on a checked test without one.",
        json_schema_extra={"propertyNames": {"enum": _ORIENTATION}},
    )


class VerdictCheckIn(ApiModel):
    """Verdict fields to check without saving; empty: the stored draft is checked."""

    model_config = ConfigDict(extra="forbid")

    veracity: str | None = Field(default=None, json_schema_extra={"enum": _VERACITY})
    context_need: str | None = Field(default=None, json_schema_extra={"enum": _CONTEXT_NEED})
    context_types: list[str] = Field(
        default_factory=list,
        max_length=12,
        json_schema_extra={"items": {"type": "string", "enum": _CONTEXT_TYPES}},
    )
    note: str | None = Field(default=None, max_length=4000)
    would_change: str | None = Field(default=None, max_length=4000)
    certainty: str | None = Field(default=None, json_schema_extra={"enum": _CERTAINTY})
    orientation: dict[str, bool] = Field(
        default_factory=dict, json_schema_extra={"propertyNames": {"enum": _ORIENTATION}}
    )
    orientation_notes: dict[str, str] = Field(
        default_factory=dict, json_schema_extra={"propertyNames": {"enum": _ORIENTATION}}
    )


class ReadinessChecklistOut(ApiModel):
    framing: bool
    """The framing (truth conditions) is written."""
    evidence_accepted: int
    evidence_proposed: int
    evidence_sufficient: bool | None
    """For Exact and False: one primary source or two independent sources; ``None`` for
    the other verdicts."""
    verdict_draft: str | None
    """``draft``, ``submitted`` or ``None`` when no verdict is written."""
    orientation: str
    """Orientation tests checked, e.g. ``4/6``."""


class ReadinessOut(ApiModel):
    """Dry run of the submission: nothing is written."""

    case: str
    status: str
    role: str
    """investigator, validator, reviewer, contributor or reader."""
    ready: bool
    """True when nothing blocks the submission."""
    blocking: list[dict[str, Any]]
    """Every blocking problem at once: ``field``, ``message`` and, for a closed value,
    ``allowed``."""
    warnings: list[str]
    """Advice: framing that repeats the claim, chronology gap before the post, accepted
    evidence pointing the other way."""
    checklist: ReadinessChecklistOut


class SubmitIn(ApiModel):
    model_config = ConfigDict(extra="forbid")

    reason: str | None = Field(default=None, max_length=2000)


class ReviewIn(ApiModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["approve", "request_changes"]
    best_objection: str = Field(max_length=4000)
    objection_answer: str | None = Field(default=None, max_length=4000)
    orientation: dict[str, bool] = Field(default_factory=dict)
    confirm_orientation: bool = False
    """Check the six orientation tests at once: you confirm the writer's checks and written
    answers (``orientation`` is then ignored)."""
    premortem: str | None = Field(default=None, max_length=4000)
    comment: str | None = Field(default=None, max_length=4000)
    publish: bool = False
    """Approve and publish in one action (``approve`` only, ``cases:decide``): no separate
    validation. The reviewer is still never the writer of the verdict."""
    reason: str | None = Field(default=None, max_length=2000)
    """Validation reason recorded with the publication (``publish`` only)."""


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
    orientation_notes: dict[str, str] | None = None
    """Written answers to the orientation tests (``cases:review`` holders only)."""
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
            orientation_notes=dict(row.orientation_notes or {}) if team else None,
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
    case_status: str | None = None
    """Status of the case right after this review (``published`` when it also published);
    only in the answer to the review itself."""

    @classmethod
    def of(
        cls, row: CaseReview, *, premortem_suggested: bool, case_status: str | None = None
    ) -> ReviewOut:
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
            case_status=case_status,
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
