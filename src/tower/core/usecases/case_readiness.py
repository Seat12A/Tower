"""Where a case stands for the person looking at it, and whether its verdict can go to
review (dry run of ``submit_verdict``, nothing is written). Used by the MCP and the API.

The proposed verdict stays hidden from people without ``cases:review``: this module is
only called for them.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tower.core.domain.cases import CaseStatus, normalize_status
from tower.core.domain.methodology import (
    NEEDS_EVIDENCE,
    ContributionStatus,
    EvidenceItem,
    EvidenceSide,
    OrientationTest,
    SourceRank,
    chronology_warnings,
    evidence_sufficient,
    framing_warnings,
    verdict_problems,
)
from tower.core.domain.security import Actor, Permission
from tower.core.models.cases import (
    Case,
    CaseEvent,
    CaseEvidence,
    CaseInstruction,
    CaseNoteProposal,
    CaseVerdict,
)
from tower.core.models.factcheck import Verdict
from tower.core.models.ingestion import ContentItem
from tower.core.usecases.cases import CaseRef, get_case, is_investigator

__all__ = ["case_progress", "verdict_readiness"]

_X_EPOCH_MS = 1288834974657
_OPEN = ("draft", "submitted")
_AGREES = {
    "true": EvidenceSide.SUPPORTS.value,
    "false": EvidenceSide.REFUTES.value,
    "misleading": EvidenceSide.REFUTES.value,
}


def _x_post_date(x_post_id: int | None) -> date | None:
    """Date of an X post from its snowflake id (no API call)."""
    if x_post_id is None or x_post_id < 1 << 22:
        return None
    return datetime.fromtimestamp(((x_post_id >> 22) + _X_EPOCH_MS) / 1000, UTC).date()


async def _post_date(session: AsyncSession, case: Case) -> date | None:
    if case.content_id is not None:
        content = await session.get(ContentItem, case.content_id)
        if content is not None and content.created_at_platform is not None:
            return content.created_at_platform.date()
        if content is not None and content.platform == "x" and content.external_id.isdigit():
            return _x_post_date(int(content.external_id))
    return _x_post_date(case.x_post_id)


def _role(actor: Actor, case: Case) -> str:
    if is_investigator(actor, case):
        return "investigator"
    if actor.can(Permission.CASE_DECIDE):
        return "validator"
    if actor.can(Permission.CASE_REVIEW):
        return "reviewer"
    return "contributor" if actor.can(Permission.CASE_READ) else "reader"


async def _evidence(session: AsyncSession, case: Case) -> list[CaseEvidence]:
    rows = await session.scalars(
        select(CaseEvidence)
        .where(
            CaseEvidence.case_id == case.id,
            CaseEvidence.status != ContributionStatus.REJECTED.value,
        )
        .order_by(CaseEvidence.id)
    )
    return list(rows.all())


async def _notes_before_verdict_change(session: AsyncSession, case: Case) -> int:
    """Accepted note proposals written before the latest draft that changed the verdict
    (the history only names the changed fields, never the values)."""
    changed_at = await session.scalar(
        select(CaseEvent.created_at)
        .where(
            CaseEvent.case_id == case.id,
            CaseEvent.kind == "verdict",
            CaseEvent.data["changed"].contains(["veracity"]),
        )
        .order_by(CaseEvent.id.desc())
        .limit(1)
    )
    if changed_at is None:
        return 0
    rows = await session.scalars(
        select(CaseNoteProposal.id).where(
            CaseNoteProposal.case_id == case.id,
            CaseNoteProposal.status == ContributionStatus.ACCEPTED.value,
            CaseNoteProposal.created_at < changed_at,
        )
    )
    return len(rows.all())


async def _ai_suggestion(session: AsyncSession, case: Case) -> dict[str, Any] | None:
    """The label of the automatic investigation linked to the case (never a verdict)."""
    if case.verdict_id is None:
        return None
    row = await session.get(Verdict, case.verdict_id)
    if row is None:
        return None
    flags = row.flags or {}
    return {
        "veracity": row.veracity,
        "context_need": row.context_need,
        "context_types": list(row.context_types or []),
        "confidence_band": flags.get("confidence_band"),
        "status": row.status,
        "note": "suggestion of the automatic investigation, not a Seat 12A verdict",
    }


def _draft_fields(row: CaseVerdict | None, draft: dict[str, Any] | None) -> dict[str, Any] | None:
    if draft is not None:
        return draft
    if row is None:
        return None
    return {
        "veracity": row.veracity,
        "context_need": row.context_need,
        "context_types": list(row.context_types or []),
        "note": row.note or "",
        "would_change": row.would_change or "",
        "certainty": row.certainty or "",
        "orientation": dict(row.orientation or {}),
        "orientation_notes": dict(row.orientation_notes or {}),
    }


async def verdict_readiness(
    session: AsyncSession,
    actor: Actor,
    ref: CaseRef,
    *,
    draft: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Every check of the submission at once, on ``draft`` (fields of ``PUT /verdict``)
    or else on the stored draft. ``ready`` is true when nothing blocks the submission;
    ``warnings`` are advice (framing, chronology, contradicting evidence)."""
    actor.require(Permission.CASE_REVIEW)
    case = await get_case(session, actor, ref)
    status = normalize_status(case.status)
    role = _role(actor, case)
    framing = await session.get(CaseInstruction, case.id)
    row = await session.scalar(
        select(CaseVerdict).where(CaseVerdict.case_id == case.id, CaseVerdict.status.in_(_OPEN))
    )
    evidence = await _evidence(session, case)
    accepted = [e for e in evidence if e.status == ContributionStatus.ACCEPTED.value]
    fields = _draft_fields(row, draft)

    blocking: list[dict[str, Any]] = []
    warnings: list[str] = []
    if role != "investigator":
        blocking.append({"field": "role", "message": "Only the case investigator submits"})
    if status is not CaseStatus.INVESTIGATING:
        blocking.append({"field": "status", "message": "Only a case in investigation is submitted"})
    if framing is None:
        blocking.append({"field": "framing", "message": "Write the case framing first"})
    else:
        claim = " ".join(x for x in (case.title, framing.neutral_claim) if x)
        warnings.extend(framing_warnings(claim, framing.true_if, framing.false_if))

    orientation_done: list[str] = []
    sufficient: bool | None = None
    if fields is None:
        blocking.append({"field": "verdict", "message": "Write the verdict draft"})
    else:
        blocking.extend(
            verdict_problems(
                veracity=str(fields.get("veracity", "")),
                context_need=str(fields.get("context_need", "")),
                context_types=list(fields.get("context_types") or []),
                note=str(fields.get("note") or ""),
                would_change=str(fields.get("would_change") or ""),
                certainty=str(fields.get("certainty") or ""),
            )
        )
        checks = fields.get("orientation") or {}
        orientation_done = [t.value for t in OrientationTest if checks.get(t.value)]
        notes = fields.get("orientation_notes") or {}
        unjustified = [t for t in orientation_done if not str(notes.get(t) or "").strip()]
        if unjustified:
            warnings.append(
                "Checked orientation test(s) without a written answer: "
                + ", ".join(unjustified)
                + " (orientation_notes)"
            )
        missing = [t.value for t in OrientationTest if t.value not in orientation_done]
        if missing:
            blocking.append(
                {
                    "field": "orientation",
                    "message": "The six orientation tests must all be checked",
                    "missing": missing,
                }
            )
        veracity = str(fields.get("veracity", ""))
        if veracity in {v.value for v in NEEDS_EVIDENCE}:
            sufficient = evidence_sufficient(
                EvidenceItem(
                    rank=SourceRank(e.source_rank),
                    origin=e.origin,
                    stakeholder=e.stakeholder,
                    competent=e.competent,
                )
                for e in accepted
            )
            if not sufficient:
                blocking.append(
                    {
                        "field": "evidence",
                        "message": "A true or false verdict needs one primary source or "
                        "two independent sources among the accepted evidence",
                    }
                )
        agrees = _AGREES.get(veracity)
        if agrees is not None:
            against = [e for e in accepted if e.side != agrees]
            if against:
                warnings.append(
                    f"{len(against)} accepted evidence item(s) point the other way: answer "
                    "them in the note or the fact sheet, or have them rejected"
                )
        stale = await _notes_before_verdict_change(session, case)
        if stale:
            warnings.append(
                f"{stale} accepted note proposal(s) predate the last change of the verdict: "
                "check they still agree with it, or ask their authors to edit or withdraw them"
            )
        if row is not None and row.status != "draft":
            blocking.append(
                {"field": "verdict", "message": "Already submitted: wait for the review"}
            )

    dated = [e.source_date for e in evidence if e.source_date is not None]
    warnings.extend(chronology_warnings(await _post_date(session, case), dated))
    return {
        "case": case.short_id,
        "status": status.value,
        "role": role,
        "ready": not blocking,
        "blocking": blocking,
        "warnings": warnings,
        "checklist": {
            "framing": framing is not None,
            "evidence_accepted": len(accepted),
            "evidence_proposed": sum(
                e.status == ContributionStatus.PROPOSED.value for e in evidence
            ),
            "evidence_sufficient": sufficient,
            "verdict_draft": None if row is None else row.status,
            "orientation": f"{len(orientation_done)}/6",
        },
    }


def _next_step(
    role: str, status: CaseStatus, report: dict[str, Any] | None, *, approved: bool = False
) -> str:
    if status in (CaseStatus.REQUESTED,):
        return "Take the case (become its investigator) to start the instruction"
    if status is CaseStatus.REVIEWING:
        if role == "investigator":
            return "Wait for the review of your verdict"
        if approved:
            if role == "validator":
                return (
                    "Approved by a reviewer: validate it to publish (POST /v1/cases/{id}/validate)"
                )
            return "Approved: waiting for an editor to validate it"
        if role == "validator":
            return (
                "Review the submitted verdict (get_method step 'review', get_review_dossier), "
                "then review_verdict with publish=true: approve and publish in one action"
            )
        return (
            "Review the submitted verdict (get_method step 'review', get_review_dossier, "
            "then review_verdict)"
        )
    if status is not CaseStatus.INVESTIGATING or report is None:
        return "Nothing to do on this case"
    if role != "investigator":
        return "Add evidence or propose a note (submit_contribution)"
    check = report["checklist"]
    if not check["framing"]:
        return "Write the framing (PUT /v1/cases/{id}/framing): truth conditions first"
    if check["evidence_accepted"] == 0:
        return "Gather and accept evidence for and against the claim"
    if check["verdict_draft"] is None:
        return "Write the verdict draft with save_verdict_draft (not a note proposal)"
    if not report["ready"]:
        return "Fix the blocking points listed by check_verdict_readiness"
    return "Submit the verdict for review with submit_verdict"


async def case_progress(session: AsyncSession, actor: Actor, ref: CaseRef) -> dict[str, Any]:
    """Role of the person, checklist and next step (team view of ``get_case``)."""
    case = await get_case(session, actor, ref)
    status = normalize_status(case.status)
    role = _role(actor, case)
    report: dict[str, Any] | None = None
    if actor.can(Permission.CASE_REVIEW):
        report = await verdict_readiness(session, actor, ref)
    approved = False
    if status is CaseStatus.REVIEWING and actor.can(Permission.CASE_REVIEW):
        from tower.core.usecases.case_verdicts import fresh_approvals

        row = await session.scalar(
            select(CaseVerdict).where(
                CaseVerdict.case_id == case.id, CaseVerdict.status == "submitted"
            )
        )
        approved = row is not None and bool(await fresh_approvals(session, row))
    out: dict[str, Any] = {
        "role": role,
        "next_step": _next_step(role, status, report, approved=approved),
    }
    if report is not None:
        out.update(
            checklist=report["checklist"],
            blocking=report["blocking"] if status is CaseStatus.INVESTIGATING else [],
            warnings=report["warnings"],
            ai_suggestion=await _ai_suggestion(session, case),
        )
    return out
