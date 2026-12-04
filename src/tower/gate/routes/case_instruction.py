"""Instruction of a case: framing, evidence, note proposals, AI request."""

from __future__ import annotations

import uuid

from fastapi import APIRouter

from tower.core.usecases import case_instruction as uc
from tower.gate.deps import ActorDep, ReadSession, WriteSession
from tower.gate.schemas import CaseId
from tower.gate.schemas_instruction import (
    AiRequestOut,
    DecisionIn,
    EvidenceIn,
    EvidenceOut,
    FramingIn,
    FramingOut,
    InstructionOut,
    NoteIn,
    NoteProposalOut,
)

router = APIRouter(prefix="/v1/cases", tags=["cases"])


@router.get("/{case_id}/instruction", response_model=InstructionOut)
async def get_instruction(case_id: CaseId, actor: ActorDep, session: ReadSession) -> InstructionOut:
    """Framing, evidence and note proposals (``cases:read``). Rejected rows and
    contributor identities are for ``cases:review`` holders."""
    view = await uc.get_instruction(session, actor, case_id)
    return InstructionOut.of(view, account_id=actor.account_id)


@router.put("/{case_id}/framing", response_model=FramingOut)
async def set_framing(
    case_id: CaseId, body: FramingIn, actor: ActorDep, session: WriteSession
) -> FramingOut:
    """Write or revise the framing (investigator; reason once research started)."""
    row = await uc.set_framing(
        session,
        actor,
        case_id,
        neutral_claim=body.neutral_claim,
        true_if=body.true_if,
        false_if=body.false_if,
        intuition=body.intuition,
        hypotheses=body.hypotheses,
        reason=body.reason,
    )
    return FramingOut.of(row)


@router.post("/{case_id}/evidence", response_model=EvidenceOut, status_code=201)
async def add_evidence(
    case_id: CaseId, body: EvidenceIn, actor: ActorDep, session: WriteSession
) -> EvidenceOut:
    """Add evidence: accepted for the investigator, proposed for a contributor
    (``cases:contribute``)."""
    row = await uc.add_evidence(session, actor, case_id, **body.model_dump())
    return EvidenceOut.of(row, account_id=actor.account_id, reveal=False)


@router.post("/{case_id}/evidence/{evidence_id}/decision", response_model=EvidenceOut)
async def decide_evidence(
    case_id: CaseId,
    evidence_id: uuid.UUID,
    body: DecisionIn,
    actor: ActorDep,
    session: WriteSession,
) -> EvidenceOut:
    """Accept or reject proposed evidence (investigator or ``cases:decide``)."""
    row = await uc.decide_evidence(
        session, actor, case_id, evidence_id, accept=body.accept, reason=body.reason
    )
    return EvidenceOut.of(row, account_id=actor.account_id, reveal=True)


@router.post("/{case_id}/notes", response_model=NoteProposalOut, status_code=201)
async def propose_note(
    case_id: CaseId, body: NoteIn, actor: ActorDep, session: WriteSession
) -> NoteProposalOut:
    """Propose the wording of the context note (``cases:contribute``)."""
    row = await uc.propose_note(session, actor, case_id, **body.model_dump())
    return NoteProposalOut.of(row, account_id=actor.account_id, reveal=False)


@router.post("/{case_id}/notes/{note_id}/decision", response_model=NoteProposalOut)
async def decide_note(
    case_id: CaseId,
    note_id: uuid.UUID,
    body: DecisionIn,
    actor: ActorDep,
    session: WriteSession,
) -> NoteProposalOut:
    """Accept or reject a proposed note (investigator or ``cases:decide``)."""
    row = await uc.decide_note(
        session, actor, case_id, note_id, accept=body.accept, reason=body.reason
    )
    return NoteProposalOut.of(row, account_id=actor.account_id, reveal=True)


@router.post("/{case_id}/ai-request", response_model=AiRequestOut, status_code=202)
async def request_ai(case_id: CaseId, actor: ActorDep, session: WriteSession) -> AiRequestOut:
    """Queue the automatic investigation of the case content (``factcheck:ai_request``)."""
    job_id = await uc.request_ai(session, actor, case_id)
    return AiRequestOut(job_id=None if job_id is None else str(job_id), duplicate=job_id is None)
