"""Verdict of a case: draft, submission, review, validation, corrections (docs/cases.md).

The proposed verdict stays hidden until validation: events and history rows never carry
the veracity of a draft. A validated verdict is also activated for the claim group the
case is linked to (``Verdict`` of the public pipeline API), when there is one.
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from tower.core.domain import error_codes as ec
from tower.core.domain.cases import CaseStatus, normalize_status, stored_values
from tower.core.domain.errors import InvalidInput, InvalidTransition, PermissionDenied
from tower.core.domain.factcheck.values import NoteStatus, Regime, TranslationOrigin, VerdictStatus
from tower.core.domain.methodology import (
    FACT_SHEET_MAX,
    NEEDS_EVIDENCE,
    TEXT_MAX,
    ContributionStatus,
    CorrectionKind,
    EvidenceItem,
    OrientationTest,
    ReviewVerdict,
    Risk,
    SourceRank,
    check_objection,
    check_url,
    evidence_sufficient,
    parse_orientation,
    parse_orientation_notes,
    parse_verdict,
    require_orientation,
)
from tower.core.domain.platforms import parse_platform, validate_external_id
from tower.core.domain.security import Actor, Permission
from tower.core.events.outbox import publish
from tower.core.factcheck import names
from tower.core.models.cases import (
    Case,
    CaseEvent,
    CaseEvidence,
    CaseInstruction,
    CaseReview,
    CaseVerdict,
)
from tower.core.models.factcheck import (
    CaseClaimGroup,
    ClaimGroup,
    ContextNote,
    ContextNoteTranslation,
    Verdict,
)
from tower.core.models.ingestion import ContentItem
from tower.core.usecases.cases import (
    CaseRef,
    add_case_event,
    apply_transition,
    get_case,
    lock_case,
    publish_case_event,
    require_investigator,
)
from tower.core.usecases.drafts import activate_group_verdict

_LANG = re.compile(r"^[a-z]{2}$")
LINKS_MAX = 10

DRAFT = "draft"
SUBMITTED = "submitted"
PUBLISHED = "published"
SUPERSEDED = "superseded"
OPEN_STATUSES = (DRAFT, SUBMITTED)


# --- helpers ------------------------------------------------------------------------------


def _bad(message: str, code: ec.ErrorCode = ec.DOS_BAD_VERDICT, **details: object) -> InvalidInput:
    return InvalidInput(message, code=code, **details)


@dataclass(frozen=True, slots=True)
class VerdictFields:
    """A verdict checked against the methodology, ready to be stored."""

    veracity: str
    context_need: str
    context_types: list[str]
    note: str
    note_lang: str
    links: list[str]
    fact_sheet: str | None
    would_change: str
    certainty: str
    orientation: dict[str, bool]
    orientation_notes: dict[str, str]


def check_fields(
    *,
    veracity: str,
    context_need: str,
    context_types: Sequence[str],
    note: str,
    note_lang: str,
    links: Sequence[str],
    fact_sheet: str | None,
    would_change: str,
    certainty: str,
    orientation: dict[str, bool],
    orientation_notes: dict[str, str] | None = None,
) -> VerdictFields:
    """Methodology rules (coherence, note, uncertainty vocabulary) plus the shape of the
    language, the links and the fact sheet. The orientation tests may be partial."""
    parsed = parse_verdict(
        veracity=veracity,
        context_need=context_need,
        context_types=context_types,
        note=note,
        would_change=would_change,
        certainty=certainty,
    )
    lang = note_lang.strip().lower()
    if not _LANG.match(lang):
        raise _bad("The note language is a two-letter code", note_lang=lang[:16])
    clean_links = list(dict.fromkeys(url for raw in links if (url := check_url(raw))))
    if len(clean_links) > LINKS_MAX:
        raise _bad("Too many links", max_links=LINKS_MAX)
    sheet = fact_sheet.strip() if fact_sheet and fact_sheet.strip() else None
    if sheet is not None and len(sheet) > FACT_SHEET_MAX:
        raise _bad("Fact sheet too long", max_chars=FACT_SHEET_MAX)
    return VerdictFields(
        veracity=parsed.veracity.value,
        context_need=parsed.context_need.value,
        context_types=[t.value for t in parsed.context_types],
        note=parsed.note,
        note_lang=lang,
        links=clean_links,
        fact_sheet=sheet,
        would_change=parsed.would_change,
        certainty=parsed.certainty.value,
        orientation=parse_orientation(orientation),
        orientation_notes=parse_orientation_notes(orientation_notes or {}),
    )


def _apply_fields(row: CaseVerdict, f: VerdictFields) -> None:
    row.veracity = f.veracity
    row.context_need = f.context_need
    row.context_types = f.context_types
    row.note = f.note
    row.note_lang = f.note_lang
    row.links = f.links
    row.fact_sheet = f.fact_sheet
    row.would_change = f.would_change
    row.certainty = f.certainty
    row.orientation = f.orientation
    row.orientation_notes = f.orientation_notes


def _status_of(case: Case) -> CaseStatus:
    return normalize_status(case.status)


def _require_status(case: Case, expected: CaseStatus, message: str) -> None:
    if _status_of(case) is not expected:
        raise InvalidTransition(message, current=_status_of(case).value, expected=expected.value)


async def _next_version(session: AsyncSession, case: Case) -> int:
    top = await session.scalar(
        select(func.max(CaseVerdict.version)).where(CaseVerdict.case_id == case.id)
    )
    return int(top or 0) + 1


async def _open_row(session: AsyncSession, case: Case, *, lock: bool = True) -> CaseVerdict | None:
    stmt = select(CaseVerdict).where(
        CaseVerdict.case_id == case.id, CaseVerdict.status.in_(OPEN_STATUSES)
    )
    return await session.scalar(stmt.with_for_update() if lock else stmt)


async def _published_row(
    session: AsyncSession, case: Case, *, lock: bool = False
) -> CaseVerdict | None:
    stmt = select(CaseVerdict).where(
        CaseVerdict.case_id == case.id, CaseVerdict.status == PUBLISHED
    )
    return await session.scalar(stmt.with_for_update() if lock else stmt)


def _is_drafter(actor: Actor, row: CaseVerdict) -> bool:
    if row.drafter_account_id is not None and actor.account_id == row.drafter_account_id:
        return True
    return actor.label == row.drafted_by


def is_writer(actor: Actor, row: CaseVerdict) -> bool:
    """Did this person write the verdict row (then they never review or validate it)?"""
    return _is_drafter(actor, row)


def _drafter_error(case: Case) -> PermissionDenied:
    return PermissionDenied(
        "The writer of the verdict cannot review or validate it",
        code=ec.DOS_REVIEW_BY_DRAFTER,
        case=case.short_id,
    )


# --- 1. draft -----------------------------------------------------------------------------


async def save_verdict(
    session: AsyncSession,
    actor: Actor,
    ref: CaseRef,
    *,
    veracity: str,
    context_need: str,
    context_types: Sequence[str],
    note: str,
    note_lang: str,
    links: Sequence[str] = (),
    fact_sheet: str | None = None,
    would_change: str,
    certainty: str,
    orientation: dict[str, bool],
    orientation_notes: dict[str, str] | None = None,
) -> CaseVerdict:
    """Write or replace the draft verdict of a case in investigation (investigator only).
    Orientation tests may be partial here; ``submit_verdict`` requires all six."""
    case = await lock_case(session, actor, ref)
    require_investigator(actor, case)
    _require_status(case, CaseStatus.INVESTIGATING, "A verdict is written during investigation")
    framed = await session.get(CaseInstruction, case.id)
    if framed is None:
        raise InvalidInput(
            "Write the case framing before the verdict", code=ec.DOS_FRAMING_REQUIRED
        )
    fields = check_fields(
        veracity=veracity,
        context_need=context_need,
        context_types=context_types,
        note=note,
        note_lang=note_lang,
        links=links,
        fact_sheet=fact_sheet,
        would_change=would_change,
        certainty=certainty,
        orientation=orientation,
        orientation_notes=orientation_notes,
    )
    row = await _open_row(session, case)
    if row is not None and row.status != DRAFT:
        raise InvalidTransition(
            "A submitted verdict cannot be edited: the reviewer sends it back first",
            current=row.status,
        )
    changed: list[str] = []
    if row is None:
        row = CaseVerdict(
            case_id=case.id,
            version=await _next_version(session, case),
            status=DRAFT,
            drafted_by=actor.label,
            drafter_account_id=actor.account_id,
        )
        _apply_fields(row, fields)
        session.add(row)
    else:
        # Names of the changed fields only: history rows never carry a draft's values.
        changed = [
            name
            for name in VerdictFields.__dataclass_fields__
            if getattr(row, name) != getattr(fields, name)
        ]
        _apply_fields(row, fields)
        row.drafted_by = actor.label
        row.drafter_account_id = actor.account_id
        row.updated_at = func.now()
    await session.flush()
    await session.refresh(row)
    revision = 1 + int(
        await session.scalar(
            select(func.count())
            .select_from(CaseEvent)
            .where(
                CaseEvent.case_id == case.id,
                CaseEvent.kind == "verdict",
                CaseEvent.data["step"].astext == "draft",
                CaseEvent.data["version"].astext == str(row.version),
            )
        )
        or 0
    )
    await add_case_event(
        session,
        case,
        actor,
        "verdict",
        data={
            "step": "draft",
            "version": row.version,
            "revision": revision,
            "changed": changed,
        },
    )
    await publish_case_event(session, "case.verdict_drafted", case, actor, version=row.version)
    return row


# --- 2. submission ------------------------------------------------------------------------


async def _accepted_evidence(session: AsyncSession, case: Case) -> list[EvidenceItem]:
    rows = await session.scalars(
        select(CaseEvidence).where(
            CaseEvidence.case_id == case.id,
            CaseEvidence.status == ContributionStatus.ACCEPTED.value,
        )
    )
    return [
        EvidenceItem(
            rank=SourceRank(row.source_rank),
            origin=row.origin,
            stakeholder=row.stakeholder,
            competent=row.competent,
        )
        for row in rows
    ]


async def submit_verdict(
    session: AsyncSession, actor: Actor, ref: CaseRef, *, reason: str | None = None
) -> Case:
    """Submit the draft for review: the six orientation tests are all checked and a
    true or false verdict rests on sufficient evidence. The case moves to ``reviewing``."""
    case = await lock_case(session, actor, ref)
    require_investigator(actor, case)
    _require_status(case, CaseStatus.INVESTIGATING, "Only a case in investigation is submitted")
    row = await _open_row(session, case)
    if row is None or row.status != DRAFT:
        raise InvalidInput("Write the verdict before submitting it", code=ec.DOS_NO_VERDICT)
    require_orientation(row.orientation)
    if row.veracity in {v.value for v in NEEDS_EVIDENCE} and not evidence_sufficient(
        await _accepted_evidence(session, case)
    ):
        raise InvalidInput(
            "A true or false verdict needs one primary source or two independent sources",
            code=ec.DOS_INSUFFICIENT_EVIDENCE,
            veracity=row.veracity,
        )
    row.status = SUBMITTED
    row.submitted_at = func.now()
    row.updated_at = func.now()
    await session.flush()
    await session.refresh(row)
    await add_case_event(
        session,
        case,
        actor,
        "verdict",
        reason=reason,
        data={"step": "submit", "version": row.version},
    )
    return await apply_transition(
        session, actor, case, CaseStatus.REVIEWING, reason=reason, data={"version": row.version}
    )


# --- 3. review ----------------------------------------------------------------------------


def premortem_suggested(case: Case) -> bool:
    """A case with a risk of harm gets a pre-mortem suggested at review (optional)."""
    return case.risk != Risk.NONE.value


def _clean_text(value: str | None, name: str, *, required: bool = False) -> str | None:
    text = value.strip() if value else ""
    if not text:
        if required:
            raise _bad(f"{name} is required", code=ec.DOS_BAD_REVIEW, field=name)
        return None
    if len(text) > TEXT_MAX:
        raise _bad("Text too long", code=ec.DOS_BAD_REVIEW, field=name, max_chars=TEXT_MAX)
    return text


async def review_verdict(
    session: AsyncSession,
    actor: Actor,
    ref: CaseRef,
    *,
    decision: str,
    best_objection: str,
    objection_answer: str | None = None,
    orientation: Mapping[str, bool] | None = None,
    confirm_orientation: bool = False,
    premortem: str | None = None,
    comment: str | None = None,
    publish: bool = False,
    reason: str | None = None,
) -> CaseReview:
    """Review the submitted verdict (never its writer). Approving verifies the six tests
    and answers the written best objection; requesting changes sends the verdict back.

    ``confirm_orientation`` checks the six tests at once: the reviewer confirms the
    writer's checks and written answers instead of ticking them one by one.
    ``publish`` (approve only, ``cases:decide``): the approving reviewer is also the
    validator, and the verdict is published in the same transaction. Four eyes still
    hold: the reviewer is never the writer."""
    actor.require(Permission.CASE_REVIEW)
    try:
        verdict_decision = ReviewVerdict(decision)
    except ValueError:
        raise _bad(
            "Unknown review decision", code=ec.DOS_BAD_REVIEW, decision=str(decision)[:32]
        ) from None
    if publish:
        if verdict_decision is not ReviewVerdict.APPROVE:
            raise _bad("Only an approval can publish", code=ec.DOS_BAD_REVIEW, field="publish")
        actor.require(Permission.CASE_DECIDE)
    objection = check_objection(best_objection)
    if confirm_orientation:
        checks = {t.value: True for t in OrientationTest}
    else:
        checks = parse_orientation(orientation or {})
    answer = _clean_text(objection_answer, "objection_answer")
    note = _clean_text(premortem, "premortem")
    remark = _clean_text(comment, "comment")
    if verdict_decision is ReviewVerdict.APPROVE:
        require_orientation(checks)
        if answer is None:
            raise _bad(
                "Answer the best objection to approve",
                code=ec.DOS_BAD_REVIEW,
                field="objection_answer",
            )
    elif remark is None:
        raise _bad("Say what to change", code=ec.DOS_BAD_REVIEW, field="comment")

    case = await lock_case(session, actor, ref)
    _require_status(case, CaseStatus.REVIEWING, "Only a case in review can be reviewed")
    row = await _open_row(session, case)
    if row is None or row.status != SUBMITTED:
        raise InvalidInput("No submitted verdict to review", code=ec.DOS_NO_VERDICT)
    if _is_drafter(actor, row):
        raise _drafter_error(case)
    review = CaseReview(
        case_id=case.id,
        case_verdict_id=row.id,
        reviewer=actor.label,
        reviewer_account_id=actor.account_id,
        decision=verdict_decision.value,
        best_objection=objection,
        objection_answer=answer,
        orientation=checks,
        premortem=note,
        comment=remark,
    )
    session.add(review)
    await session.flush()
    await session.refresh(review)
    await add_case_event(
        session,
        case,
        actor,
        "review",
        reason=remark,
        data={"decision": verdict_decision.value, "version": row.version},
    )
    await publish_case_event(
        session, "case.reviewed", case, actor, decision=verdict_decision.value, version=row.version
    )
    if verdict_decision is ReviewVerdict.REQUEST_CHANGES:
        row.status = DRAFT
        row.submitted_at = None
        row.updated_at = func.now()
        await session.flush()
        await apply_transition(session, actor, case, CaseStatus.INVESTIGATING, reason=remark)
    elif publish:
        await _validate_row(session, actor, case, row, reason)
    return review


# --- 4. validation and the public bridge -----------------------------------------------------


async def _claim_group_of(session: AsyncSession, case: Case) -> ClaimGroup | None:
    group_id = await session.scalar(
        select(CaseClaimGroup.claim_group_id)
        .where(CaseClaimGroup.case_id == case.id)
        .order_by(CaseClaimGroup.created_at, CaseClaimGroup.claim_group_id)
        .limit(1)
    )
    if group_id is None and case.verdict_id is not None:
        group_id = await session.scalar(
            select(Verdict.claim_group_id).where(Verdict.id == case.verdict_id)
        )
    if group_id is None:
        return None
    group = await session.scalar(
        select(ClaimGroup).where(ClaimGroup.id == group_id).with_for_update()
    )
    if group is None or group.merged_into_id is not None:
        return None  # a merged group is never written to: in doubt, no bridge
    return group


async def _bridge(
    session: AsyncSession, actor: Actor, case: Case, row: CaseVerdict
) -> Verdict | None:
    """Activate a pipeline ``Verdict`` for the claim group of the case (public API
    ``/v1/verdicts``): the previous active verdict is superseded, the note is validated
    with its translation, ``verdict.published`` is emitted. No group, no bridge."""
    group = await _claim_group_of(session, case)
    if group is None:
        return None
    reviewer = actor.label
    verdict = Verdict(
        claim_group_id=group.id,
        veracity=row.veracity,
        context_need=row.context_need,
        context_types=list(row.context_types or []),
        status=VerdictStatus.DRAFT.value,
        flags={"source": "case", "case": case.short_id, "case_verdict_version": row.version},
        drafted_at=func.now(),
    )
    session.add(verdict)
    await session.flush()
    note = ContextNote(
        verdict_id=verdict.id,
        claim_group_id=group.id,
        context_type=row.context_types[0] if row.context_types else None,
        regime=Regime.FORMULATION.value,
        text=row.note,
        lang=row.note_lang,
        links=list(row.links or []),
        status=NoteStatus.VALIDATED.value,
    )
    session.add(note)
    await session.flush()
    session.add(
        ContextNoteTranslation(
            note_id=note.id,
            lang=row.note_lang,
            text=row.note,
            fact_sheet=row.fact_sheet,
            origin=TranslationOrigin.HUMAN.value,
            validated_by=reviewer,
        )
    )
    await activate_group_verdict(session, group, verdict, note, reviewer)
    await session.flush()
    await session.refresh(verdict)
    content = await session.get(ContentItem, case.content_id) if case.content_id else None
    await publish(
        session,
        names.VERDICT_PUBLISHED,
        {
            "verdict_id": str(verdict.public_id),
            "group_id": str(group.public_id),
            "case_id": str(case.public_id),
            "case_short_id": case.short_id,
            "veracity": verdict.veracity,
            "context_need": verdict.context_need,
            "platform": content.platform if content is not None else None,
            "external_id": content.external_id if content is not None else None,
            "retranslate_from": row.note_lang,
        },
        aggregate_type="draft",
        aggregate_id=str(verdict.public_id),
        actor=reviewer,
    )
    row.verdict_id = verdict.id
    return verdict


async def fresh_approvals(session: AsyncSession, row: CaseVerdict) -> list[CaseReview]:
    """Approving reviews of the submitted row by someone other than its writer. A review
    counts only for the content it saw: after a send-back and a new submission, earlier
    approvals are void."""
    approvals = (
        await session.scalars(
            select(CaseReview).where(
                CaseReview.case_verdict_id == row.id,
                CaseReview.decision == ReviewVerdict.APPROVE.value,
            )
        )
    ).all()
    return [
        r
        for r in approvals
        if r.reviewer_account_id is not None
        and r.reviewer_account_id != row.drafter_account_id
        and (row.submitted_at is None or r.created_at >= row.submitted_at)
    ]


async def validate(
    session: AsyncSession, actor: Actor, ref: CaseRef, *, reason: str | None = None
) -> Case:
    """Validate the submitted verdict (editor): an approving review by another person is
    required, and the validator is not the writer. Publishes the verdict, supersedes the
    previous one, activates the claim group verdict if the case has one."""
    actor.require(Permission.CASE_DECIDE)
    case = await lock_case(session, actor, ref)
    _require_status(case, CaseStatus.REVIEWING, "Only a case in review can be validated")
    row = await _open_row(session, case)
    if row is None or row.status != SUBMITTED:
        raise InvalidInput("No submitted verdict to validate", code=ec.DOS_NO_VERDICT)
    if _is_drafter(actor, row):
        raise _drafter_error(case)
    if not await fresh_approvals(session, row):
        raise InvalidInput(
            "An approving review by another person is required",
            code=ec.DOS_REVIEW_REQUIRED,
            case=case.short_id,
        )
    return await _validate_row(session, actor, case, row, reason)


async def _validate_row(
    session: AsyncSession, actor: Actor, case: Case, row: CaseVerdict, reason: str | None
) -> Case:
    """Publish the approved submitted row and move the case to ``published``."""
    await _publish_row(session, actor, case, row)
    await add_case_event(
        session,
        case,
        actor,
        "verdict",
        reason=reason,
        data={"step": "validate", "version": row.version},
    )
    return await apply_transition(
        session, actor, case, CaseStatus.PUBLISHED, reason=reason, data={"version": row.version}
    )


async def _publish_row(session: AsyncSession, actor: Actor, case: Case, row: CaseVerdict) -> None:
    """Row -> published, the previous published row -> superseded, then the bridge."""
    previous = await _published_row(session, case, lock=True)
    if previous is not None and previous.id != row.id:
        previous.status = SUPERSEDED
        previous.updated_at = func.now()
        await session.flush()  # free the "one published row per case" slot
    row.status = PUBLISHED
    row.validated_by = actor.label
    row.published_at = func.now()
    row.updated_at = func.now()
    await session.flush()
    await _bridge(session, actor, case, row)
    await session.flush()
    await session.refresh(row)


# --- 5. correction ------------------------------------------------------------------------


async def correct(
    session: AsyncSession,
    actor: Actor,
    ref: CaseRef,
    *,
    kind: str,
    reason: str,
    veracity: str,
    context_need: str,
    context_types: Sequence[str],
    note: str,
    note_lang: str,
    links: Sequence[str] = (),
    fact_sheet: str | None = None,
    would_change: str,
    certainty: str,
    orientation: dict[str, bool],
    orientation_notes: dict[str, str] | None = None,
) -> CaseVerdict:
    """Publish a corrected version of a published verdict (editor). The previous version
    is kept (superseded) and the correction is public, with its kind and reason."""
    actor.require(Permission.CASE_DECIDE)
    case = await lock_case(session, actor, ref)
    _require_status(case, CaseStatus.PUBLISHED, "Only a published case can be corrected")
    previous = await _published_row(session, case, lock=True)
    if previous is None:
        raise InvalidInput("The case has no published verdict", code=ec.DOS_NO_VERDICT)
    why = reason.strip() if reason else ""
    if not why:
        raise InvalidInput("A correction needs a public reason", code=ec.DOS_REASON_REQUIRED)
    if len(why) > TEXT_MAX:
        raise InvalidInput(
            "Text too long", code=ec.DOS_BAD_CORRECTION, field="reason", max_chars=TEXT_MAX
        )
    try:
        correction_kind = CorrectionKind(kind)
    except ValueError:
        raise InvalidInput(
            "Unknown correction kind",
            code=ec.DOS_BAD_CORRECTION,
            kind=str(kind)[:32],
            allowed=[k.value for k in CorrectionKind],
        ) from None
    fields = check_fields(
        veracity=veracity,
        context_need=context_need,
        context_types=context_types,
        note=note,
        note_lang=note_lang,
        links=links,
        fact_sheet=fact_sheet,
        would_change=would_change,
        certainty=certainty,
        orientation=orientation,
        orientation_notes=orientation_notes,
    )
    require_orientation(fields.orientation)
    changes_verdict = fields.veracity != previous.veracity
    if (correction_kind is CorrectionKind.VERDICT_CHANGE) != changes_verdict:
        raise InvalidInput(
            "A verdict_change correction changes the veracity; other kinds keep it",
            code=ec.DOS_BAD_CORRECTION,
            kind=correction_kind.value,
            previous=previous.veracity,
            new=fields.veracity,
        )
    previous.status = SUPERSEDED
    previous.updated_at = func.now()
    await session.flush()  # free the "one published row per case" slot
    row = CaseVerdict(
        case_id=case.id,
        version=await _next_version(session, case),
        status=PUBLISHED,
        drafted_by=actor.label,
        drafter_account_id=actor.account_id,
        validated_by=actor.label,
        published_at=func.now(),
        correction_of_id=previous.id,
        correction_kind=correction_kind.value,
        correction_reason=why,
    )
    _apply_fields(row, fields)
    session.add(row)
    await session.flush()
    await _bridge(session, actor, case, row)
    await session.flush()
    await session.refresh(row)
    await add_case_event(
        session,
        case,
        actor,
        "correction",
        reason=why,
        data={"kind": correction_kind.value, "version": row.version},
    )
    await publish_case_event(
        session,
        "case.corrected",
        case,
        actor,
        version=row.version,
        kind=correction_kind.value,
        previous_veracity=previous.veracity,
        veracity=row.veracity,
    )
    return row


# --- 6. reading -----------------------------------------------------------------------------


@dataclass(slots=True)
class VerdictView:
    case: Case
    published: CaseVerdict | None
    open: CaseVerdict | None
    """Draft or submitted row: only for ``cases:review`` holders (masked before validation)."""
    reviews: list[CaseReview]
    premortem_suggested: bool
    under_investigation: bool
    team: bool


async def get_verdict_view(session: AsyncSession, actor: Actor, ref: CaseRef) -> VerdictView:
    case = await get_case(session, actor, ref)
    team = actor.can(Permission.CASE_REVIEW)
    published = await _published_row(session, case)
    open_row = await _open_row(session, case, lock=False) if team else None
    reviews: list[CaseReview] = []
    shown = open_row or published
    if team and shown is not None:
        reviews = list(
            (
                await session.scalars(
                    select(CaseReview)
                    .where(CaseReview.case_verdict_id == shown.id)
                    .order_by(CaseReview.id)
                )
            ).all()
        )
    open_statuses = {
        CaseStatus.REQUESTED,
        CaseStatus.INVESTIGATING,
        CaseStatus.REVIEWING,
    }
    return VerdictView(
        case=case,
        published=published,
        open=open_row,
        reviews=reviews,
        premortem_suggested=premortem_suggested(case),
        under_investigation=_status_of(case) in open_statuses,
        team=team,
    )


# --- 7. public correction log -----------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class CorrectionEntry:
    public_id: uuid.UUID
    case_short_id: str
    version: int
    kind: str
    reason: str
    previous_veracity: str
    veracity: str
    date: datetime | None


async def list_corrections(
    session: AsyncSession,
    actor: Actor,
    *,
    limit: int = 50,
    before: uuid.UUID | None = None,
) -> list[CorrectionEntry]:
    """Public correction log, newest first. ``before`` is the ``public_id`` of the last
    entry of the previous page."""
    actor.require(Permission.CASE_READ_PUBLIC)
    previous = aliased(CaseVerdict)
    stmt = (
        select(CaseVerdict, Case.short_id, previous.veracity)
        .join(Case, Case.id == CaseVerdict.case_id)
        .join(previous, previous.id == CaseVerdict.correction_of_id)
        .where(
            CaseVerdict.correction_of_id.is_not(None),
            CaseVerdict.status.in_((PUBLISHED, SUPERSEDED)),
            Case.status.in_(stored_values(CaseStatus.PUBLISHED)),
        )
        .order_by(CaseVerdict.id.desc())
        .limit(min(max(limit, 1), 200))
    )
    if before is not None:
        cursor = await session.scalar(select(CaseVerdict.id).where(CaseVerdict.public_id == before))
        if cursor is not None:
            stmt = stmt.where(CaseVerdict.id < cursor)
    out: list[CorrectionEntry] = []
    for row, short_id, previous_veracity in (await session.execute(stmt)).all():
        out.append(
            CorrectionEntry(
                public_id=row.public_id,
                case_short_id=short_id,
                version=row.version,
                kind=row.correction_kind or "",
                reason=row.correction_reason or "",
                previous_veracity=previous_veracity,
                veracity=row.veracity,
                date=row.published_at,
            )
        )
    return out


# --- 8. fact-check status of a content ------------------------------------------------------


async def factcheck_status(
    session: AsyncSession, actor: Actor, *, platform: str, external_id: str
) -> dict[str, Any]:
    """``unverified`` (no case, or unknown content), ``in_progress`` (open case) or
    ``verified`` (published case). The case is named when verified, or to the team."""
    actor.require(Permission.CASE_READ_PUBLIC)
    plat = parse_platform(platform)
    ext = validate_external_id(plat, external_id)
    content_id = await session.scalar(
        select(ContentItem.id).where(
            ContentItem.platform == plat.value, ContentItem.external_id == ext
        )
    )
    state: dict[str, Any] = {"status": "unverified", "case": None, "veracity": None}
    if content_id is None:
        return state
    published = await session.scalar(
        select(Case)
        .where(Case.content_id == content_id, Case.status.in_(stored_values(CaseStatus.PUBLISHED)))
        .order_by(Case.id.desc())
        .limit(1)
    )
    if published is not None:
        row = await _published_row(session, published)
        return {
            "status": "verified",
            "case": published.short_id,
            "veracity": row.veracity if row is not None else None,
        }
    open_values = [
        v
        for s in (CaseStatus.REQUESTED, CaseStatus.INVESTIGATING, CaseStatus.REVIEWING)
        for v in stored_values(s)
    ]
    open_case = await session.scalar(
        select(Case)
        .where(Case.content_id == content_id, Case.status.in_(open_values))
        .order_by(Case.id.desc())
        .limit(1)
    )
    if open_case is not None:
        state["status"] = "in_progress"
        if actor.can(Permission.CASE_READ):
            state["case"] = open_case.short_id
    return state


__all__ = [
    "CorrectionEntry",
    "VerdictView",
    "correct",
    "factcheck_status",
    "get_verdict_view",
    "list_corrections",
    "premortem_suggested",
    "review_verdict",
    "save_verdict",
    "submit_verdict",
    "validate",
]
