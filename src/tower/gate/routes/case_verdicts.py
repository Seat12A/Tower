"""Verdict of a case: draft, submission, review, validation, corrections, public log."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Response

from tower.core.usecases import case_verdicts as uc
from tower.core.usecases import cases as cases_uc
from tower.gate.deps import ActorDep, ReadSession, WriteSession
from tower.gate.schemas import CaseId, CaseOut
from tower.gate.schemas_verdicts import (
    CorrectionIn,
    CorrectionOut,
    FactcheckStatusOut,
    ReadinessOut,
    ReviewIn,
    ReviewOut,
    SubmitIn,
    ValidateIn,
    VerdictCheckIn,
    VerdictIn,
    VerdictOut,
    VerdictViewOut,
)

router = APIRouter(prefix="/v1/cases", tags=["cases"])
public_router = APIRouter(tags=["cases"])

_FIELDS = (
    "veracity",
    "context_need",
    "context_types",
    "note",
    "note_lang",
    "links",
    "fact_sheet",
    "would_change",
    "certainty",
    "orientation",
    "orientation_notes",
)


def _fields(body: VerdictIn) -> dict[str, object]:
    return {name: getattr(body, name) for name in _FIELDS}


@router.put("/{case_id}/verdict", response_model=VerdictOut)
async def save_verdict(
    case_id: CaseId, body: VerdictIn, actor: ActorDep, session: WriteSession
) -> VerdictOut:
    """Write or replace the draft verdict (investigator, ``cases:review``)."""
    row = await uc.save_verdict(session, actor, case_id, **_fields(body))  # type: ignore[arg-type]
    return VerdictOut.of(row, team=True)


@router.post("/{case_id}/verdict/check", response_model=ReadinessOut)
async def check_verdict(
    case_id: CaseId,
    actor: ActorDep,
    session: ReadSession,
    body: VerdictCheckIn | None = None,
) -> ReadinessOut:
    """Dry run of the submission (``cases:review``): every blocking problem at once, and
    warnings. Checks the given fields, or the stored draft when none is given."""
    from tower.core.usecases import case_readiness

    draft = None
    if body is not None and body.veracity is not None:
        draft = body.model_dump()
    report = await case_readiness.verdict_readiness(session, actor, case_id, draft=draft)
    return ReadinessOut.model_validate(report)


@router.post("/{case_id}/verdict/submit", response_model=CaseOut)
async def submit_verdict(
    case_id: CaseId, body: SubmitIn, actor: ActorDep, session: WriteSession
) -> CaseOut:
    """Submit the draft for review (investigator): six tests checked, evidence sufficient."""
    return CaseOut.of(await uc.submit_verdict(session, actor, case_id, reason=body.reason))


@router.get("/{case_id}/verdict", response_model=VerdictViewOut)
async def get_verdict(case_id: CaseId, actor: ActorDep, session: ReadSession) -> VerdictViewOut:
    """Published verdict (``cases:read_public``); the open draft and its reviews are only
    given to ``cases:review`` holders."""
    view = await uc.get_verdict_view(session, actor, case_id)
    return VerdictViewOut(
        case=view.case.short_id,
        published=VerdictOut.of(view.published, team=view.team) if view.published else None,
        open=VerdictOut.of(view.open, team=True) if view.open else None,
        reviews=[
            ReviewOut.of(r, premortem_suggested=view.premortem_suggested) for r in view.reviews
        ],
        premortem_suggested=view.premortem_suggested,
        under_investigation=view.under_investigation,
    )


@router.post("/{case_id}/reviews", response_model=ReviewOut, status_code=201)
async def review_verdict(
    case_id: CaseId, body: ReviewIn, actor: ActorDep, session: WriteSession
) -> ReviewOut:
    """Review the submitted verdict (``cases:review``, never its writer). With
    ``publish``, an editor (``cases:decide``) approves and publishes in one action."""
    review = await uc.review_verdict(
        session,
        actor,
        case_id,
        decision=body.decision,
        best_objection=body.best_objection,
        objection_answer=body.objection_answer,
        orientation=body.orientation,
        confirm_orientation=body.confirm_orientation,
        premortem=body.premortem,
        comment=body.comment,
        publish=body.publish,
        reason=body.reason,
    )
    case = await cases_uc.get_case(session, actor, case_id)
    return ReviewOut.of(
        review,
        premortem_suggested=uc.premortem_suggested(case),
        case_status=case.status,
    )


@router.post("/{case_id}/validate", response_model=CaseOut)
async def validate(
    case_id: CaseId, body: ValidateIn, actor: ActorDep, session: WriteSession
) -> CaseOut:
    """Validate and publish the verdict (``cases:decide``)."""
    return CaseOut.of(await uc.validate(session, actor, case_id, reason=body.reason))


@router.post("/{case_id}/corrections", response_model=VerdictOut, status_code=201)
async def correct(
    case_id: CaseId, body: CorrectionIn, actor: ActorDep, session: WriteSession
) -> VerdictOut:
    """Publish a corrected version of a published verdict (``cases:decide``)."""
    row = await uc.correct(
        session,
        actor,
        case_id,
        kind=body.kind,
        reason=body.reason,
        **_fields(body),  # type: ignore[arg-type]
    )
    return VerdictOut.of(row, team=True)


@public_router.get("/v1/corrections", response_model=list[CorrectionOut])
async def list_corrections(
    response: Response,
    actor: ActorDep,
    session: ReadSession,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    before: Annotated[uuid.UUID | None, Query(description="Id of the last entry seen.")] = None,
) -> list[CorrectionOut]:
    """Public correction log, newest first (``cases:read_public``)."""
    response.headers["Cache-Control"] = "public, max-age=60"
    entries = await uc.list_corrections(session, actor, limit=limit, before=before)
    return [
        CorrectionOut(
            id=e.public_id,
            case=e.case_short_id,
            version=e.version,
            kind=e.kind,
            reason=e.reason,
            previous_veracity=e.previous_veracity,
            veracity=e.veracity,
            date=e.date,
        )
        for e in entries
    ]


@public_router.get("/v1/factcheck/status", response_model=FactcheckStatusOut)
async def factcheck_status(
    actor: ActorDep,
    session: ReadSession,
    platform: Annotated[str, Query(max_length=32)],
    external_id: Annotated[str, Query(max_length=256)],
) -> FactcheckStatusOut:
    """Fact-check state of a content: unverified, in progress or verified."""
    result = await uc.factcheck_status(session, actor, platform=platform, external_id=external_id)
    return FactcheckStatusOut(**result)
