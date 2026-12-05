"""Schemas of the case instruction routes (framing, evidence, note proposals)."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from pydantic import ConfigDict, Field

from tower.core.models.cases import CaseEvidence, CaseInstruction, CaseNoteProposal
from tower.core.usecases.case_instruction import InstructionView
from tower.gate.api_model import ApiModel


class FramingIn(ApiModel):
    model_config = ConfigDict(extra="forbid")

    neutral_claim: str = Field(max_length=4000)
    true_if: str = Field(max_length=4000)
    false_if: str = Field(max_length=4000)
    intuition: str = Field(max_length=4000)
    hypotheses: list[str] = Field(default_factory=list, max_length=12)
    reason: str | None = Field(default=None, max_length=2000)
    """Mandatory once research started (the change is traced)."""


class EvidenceIn(ApiModel):
    model_config = ConfigDict(extra="forbid")

    side: str = Field(max_length=20, description="refutes | supports")
    summary: str = Field(max_length=4000)
    source_rank: str = Field(max_length=20, description="primary | official | press | other")
    url: str | None = Field(default=None, max_length=2000)
    quote: str | None = Field(default=None, max_length=4000)
    origin: str | None = Field(default=None, max_length=200)
    competent: bool = True
    stakeholder: bool = False
    discriminating: bool = True
    source_date: date | None = None
    ai_assisted: bool = False
    conflict_of_interest: str | None = Field(default=None, max_length=4000)


class NoteIn(ApiModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(max_length=4000)
    lang: str = Field(max_length=8)
    links: list[str] = Field(default_factory=list, max_length=10)
    ai_assisted: bool = False
    conflict_of_interest: str | None = Field(default=None, max_length=4000)


class EvidenceEditIn(ApiModel):
    """Fields to change; omitted fields are kept."""

    model_config = ConfigDict(extra="forbid")

    side: str | None = Field(default=None, max_length=20, description="refutes | supports")
    summary: str | None = Field(default=None, max_length=4000)
    source_rank: str | None = Field(
        default=None, max_length=20, description="primary | official | press | other"
    )
    url: str | None = Field(default=None, max_length=2000)
    quote: str | None = Field(default=None, max_length=4000)
    origin: str | None = Field(default=None, max_length=200)
    competent: bool | None = None
    stakeholder: bool | None = None
    discriminating: bool | None = None
    source_date: date | None = None
    conflict_of_interest: str | None = Field(default=None, max_length=4000)


class NoteEditIn(ApiModel):
    model_config = ConfigDict(extra="forbid")

    text: str | None = Field(default=None, max_length=4000)
    links: list[str] | None = Field(default=None, max_length=10)


class WithdrawIn(ApiModel):
    model_config = ConfigDict(extra="forbid")

    reason: str | None = Field(default=None, max_length=1900)


class DecisionIn(ApiModel):
    model_config = ConfigDict(extra="forbid")

    accept: bool
    reason: str | None = Field(default=None, max_length=2000)


class FramingOut(ApiModel):
    neutral_claim: str
    true_if: str
    false_if: str
    intuition: str
    hypotheses: list[str]
    framed_by: str
    research_started_at: datetime | None
    revisions: int
    updated_at: datetime

    @classmethod
    def of(cls, row: CaseInstruction) -> FramingOut:
        return cls(
            neutral_claim=row.neutral_claim,
            true_if=row.true_if,
            false_if=row.false_if,
            intuition=row.intuition,
            hypotheses=list(row.hypotheses),
            framed_by=row.framed_by,
            research_started_at=row.research_started_at,
            revisions=row.revisions,
            updated_at=row.updated_at,
        )


class EvidenceOut(ApiModel):
    id: uuid.UUID
    side: str
    summary: str
    url: str | None
    quote: str | None
    source_rank: str
    origin: str
    competent: bool
    stakeholder: bool
    discriminating: bool
    source_date: date | None
    ai_assisted: bool
    conflict_of_interest: str | None
    status: str
    mine: bool
    contributed_by: str | None
    """Only for ``cases:review`` holders."""
    contributor_account_id: str | None
    """Only for ``cases:review`` holders."""
    decided_by: str | None
    decision_reason: str | None
    decided_at: datetime | None
    created_at: datetime

    @classmethod
    def of(cls, row: CaseEvidence, *, account_id: int | None, reveal: bool) -> EvidenceOut:
        return cls(
            id=row.public_id,
            side=row.side,
            summary=row.summary,
            url=row.url,
            quote=row.quote,
            source_rank=row.source_rank,
            origin=row.origin,
            competent=row.competent,
            stakeholder=row.stakeholder,
            discriminating=row.discriminating,
            source_date=row.source_date,
            ai_assisted=row.ai_assisted,
            conflict_of_interest=row.conflict_of_interest,
            status=row.status,
            mine=account_id is not None and row.contributor_account_id == account_id,
            contributed_by=row.contributed_by if reveal else None,
            contributor_account_id=(
                str(row.contributor_account_id)
                if reveal and row.contributor_account_id is not None
                else None
            ),
            decided_by=row.decided_by if reveal else None,
            decision_reason=row.decision_reason,
            decided_at=row.decided_at,
            created_at=row.created_at,
        )


class NoteProposalOut(ApiModel):
    id: uuid.UUID
    text: str
    lang: str
    links: list[str]
    ai_assisted: bool
    conflict_of_interest: str | None
    status: str
    mine: bool
    contributed_by: str | None
    """Only for ``cases:review`` holders."""
    contributor_account_id: str | None
    """Only for ``cases:review`` holders."""
    decided_by: str | None
    decision_reason: str | None
    decided_at: datetime | None
    created_at: datetime

    @classmethod
    def of(cls, row: CaseNoteProposal, *, account_id: int | None, reveal: bool) -> NoteProposalOut:
        return cls(
            id=row.public_id,
            text=row.text,
            lang=row.lang,
            links=list(row.links),
            ai_assisted=row.ai_assisted,
            conflict_of_interest=row.conflict_of_interest,
            status=row.status,
            mine=account_id is not None and row.contributor_account_id == account_id,
            contributed_by=row.contributed_by if reveal else None,
            contributor_account_id=(
                str(row.contributor_account_id)
                if reveal and row.contributor_account_id is not None
                else None
            ),
            decided_by=row.decided_by if reveal else None,
            decision_reason=row.decision_reason,
            decided_at=row.decided_at,
            created_at=row.created_at,
        )


class InstructionOut(ApiModel):
    framing: FramingOut | None
    evidence: list[EvidenceOut]
    notes: list[NoteProposalOut]

    @classmethod
    def of(cls, view: InstructionView, *, account_id: int | None) -> InstructionOut:
        reveal = view.can_see_contributors
        return cls(
            framing=FramingOut.of(view.instruction) if view.instruction else None,
            evidence=[
                EvidenceOut.of(e, account_id=account_id, reveal=reveal) for e in view.evidence
            ],
            notes=[NoteProposalOut.of(n, account_id=account_id, reveal=reveal) for n in view.notes],
        )


class AiRequestOut(ApiModel):
    job_id: str | None
    duplicate: bool
