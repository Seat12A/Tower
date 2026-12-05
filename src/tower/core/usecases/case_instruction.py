"""Instruction of a case: framing, evidence, note proposals, AI requests.

The investigator writes the truth conditions first (framing), then collects evidence.
Anyone holding ``cases:contribute`` can propose evidence or a note; the investigator (or
an editor) accepts or rejects it. A model result is a contribution, never a verdict.
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from tower.core.config import get_settings
from tower.core.domain import error_codes as ec
from tower.core.domain.cases import OPEN_STATUSES, CaseStatus, normalize_status
from tower.core.domain.errors import (
    Conflict,
    InvalidInput,
    InvalidTransition,
    NotFound,
    PermissionDenied,
)
from tower.core.domain.factcheck.checks import NOTE_MAX_CHARS, note_length
from tower.core.domain.methodology import (
    TEXT_MAX,
    ContributionStatus,
    EvidenceSide,
    SourceRank,
    check_url,
    evidence_origin,
    parse_framing,
)
from tower.core.domain.quotas import Quota
from tower.core.domain.security import Actor, Permission
from tower.core.models.cases import Case, CaseEvidence, CaseInstruction, CaseNoteProposal
from tower.core.usecases import cases as case_uc
from tower.core.usecases import quotas
from tower.core.usecases.cases import CaseRef

__all__ = [
    "InstructionView",
    "add_evidence",
    "decide_evidence",
    "decide_note",
    "get_instruction",
    "propose_note",
    "request_ai",
    "set_framing",
]

MAX_LINKS = 10
_LANG = re.compile(r"^[a-z]{2}$")
_EVIDENCE_STATUSES = frozenset({CaseStatus.REQUESTED, CaseStatus.INVESTIGATING})


@dataclass(frozen=True, slots=True)
class InstructionView:
    case: Case
    instruction: CaseInstruction | None
    evidence: list[CaseEvidence]
    notes: list[CaseNoteProposal]
    can_see_contributors: bool


def _framing_dict(row: CaseInstruction) -> dict[str, Any]:
    return {
        "neutral_claim": row.neutral_claim,
        "true_if": row.true_if,
        "false_if": row.false_if,
        "intuition": row.intuition,
        "hypotheses": list(row.hypotheses),
    }


async def _instruction(session: AsyncSession, case: Case) -> CaseInstruction | None:
    return await session.scalar(
        select(CaseInstruction).where(CaseInstruction.case_id == case.id).with_for_update()
    )


def _status(case: Case) -> CaseStatus:
    return normalize_status(case.status)


def _text(value: str | None, field: str, *, required: bool) -> str | None:
    text = value.strip() if value else ""
    if not text:
        if required:
            raise InvalidInput("Text required", code=ec.DOS_BAD_EVIDENCE, field=field)
        return None
    if len(text) > TEXT_MAX:
        raise InvalidInput(
            "Text too long", code=ec.DOS_BAD_EVIDENCE, field=field, max_chars=TEXT_MAX
        )
    return text


# --- framing ---------------------------------------------------------------------------


async def set_framing(
    session: AsyncSession,
    actor: Actor,
    ref: CaseRef,
    *,
    neutral_claim: str,
    true_if: str,
    false_if: str,
    intuition: str,
    hypotheses: Sequence[str] = (),
    reason: str | None = None,
) -> CaseInstruction:
    """Write (or revise) the framing. Once research started, a change needs a reason and
    is traced (revision counter and before/after in the case history)."""
    case = await case_uc.lock_case(session, actor, ref)
    case_uc.require_investigator(actor, case)
    if _status(case) is not CaseStatus.INVESTIGATING:
        raise InvalidTransition(
            "The framing is written while the case is being investigated",
            current=_status(case).value,
        )
    framing = parse_framing(
        neutral_claim=neutral_claim,
        true_if=true_if,
        false_if=false_if,
        intuition=intuition,
        hypotheses=hypotheses,
    )
    reason = reason.strip()[:2000] if reason and reason.strip() else None
    row = await _instruction(session, case)
    after = {
        "neutral_claim": framing.neutral_claim,
        "true_if": framing.true_if,
        "false_if": framing.false_if,
        "intuition": framing.intuition,
        "hypotheses": list(framing.hypotheses),
    }
    if row is None:
        row = CaseInstruction(case_id=case.id, framed_by=actor.label, **after)
        session.add(row)
        data: dict[str, Any] = {"after": after}
    else:
        before = _framing_dict(row)
        traced = row.research_started_at is not None
        if traced and not reason:
            raise InvalidInput(
                "A reason is required to change the framing after research started",
                code=ec.DOS_REVISION_REASON_REQUIRED,
            )
        for key, value in after.items():
            setattr(row, key, value)
        if traced:
            row.revisions += 1
        row.updated_at = func.now()
        data = {"before": before, "after": after}
    await session.flush()
    await case_uc.add_case_event(session, case, actor, "framing", reason=reason, data=data)
    await case_uc.publish_case_event(
        session, "case.framed", case, actor, revision=row.revisions or 0
    )
    return row


# --- evidence --------------------------------------------------------------------------


async def add_evidence(
    session: AsyncSession,
    actor: Actor,
    ref: CaseRef,
    *,
    side: str,
    summary: str,
    source_rank: str,
    url: str | None = None,
    quote: str | None = None,
    origin: str | None = None,
    competent: bool = True,
    stakeholder: bool = False,
    discriminating: bool = True,
    source_date: date | None = None,
    ai_assisted: bool = False,
    conflict_of_interest: str | None = None,
) -> CaseEvidence:
    """Add one evidence item: accepted at once for the investigator (framing first),
    proposed for anyone else (``cases:contribute``, daily quota)."""
    case = await case_uc.lock_case(session, actor, ref)
    if _status(case) not in _EVIDENCE_STATUSES:
        raise InvalidTransition(
            "Evidence is added while the case is requested or investigated",
            current=_status(case).value,
        )
    try:
        side_value = EvidenceSide(side).value
        rank_value = SourceRank(source_rank).value
    except ValueError:
        raise InvalidInput(
            "Unknown evidence side or source rank", code=ec.DOS_BAD_EVIDENCE
        ) from None
    summary_value = _text(summary, "summary", required=True) or ""
    quote_value = _text(quote, "quote", required=False)
    coi_value = _text(conflict_of_interest, "conflict_of_interest", required=False)
    url_value = check_url(url)
    origin_value = evidence_origin(url_value, origin)
    by_investigator = actor.can(Permission.CASE_REVIEW) and case_uc.is_investigator(actor, case)
    instruction: CaseInstruction | None = None
    if by_investigator:
        instruction = await _instruction(session, case)
        if instruction is None:
            raise InvalidTransition(
                "Write the framing before adding evidence",
                code=ec.DOS_FRAMING_REQUIRED,
                case=case.short_id,
            )
    else:
        actor.require(Permission.CASE_CONTRIBUTE)
        await quotas.consume(session, actor, Quota.CONTRIBUTIONS_SUBMIT)
    row = CaseEvidence(
        case_id=case.id,
        side=side_value,
        summary=summary_value,
        url=url_value,
        quote=quote_value,
        source_rank=rank_value,
        origin=origin_value,
        competent=competent,
        stakeholder=stakeholder,
        discriminating=discriminating,
        source_date=source_date,
        ai_assisted=ai_assisted,
        conflict_of_interest=coi_value,
        status=(
            ContributionStatus.ACCEPTED if by_investigator else ContributionStatus.PROPOSED
        ).value,
        contributed_by=actor.label,
        contributor_account_id=actor.account_id,
    )
    if by_investigator:
        row.decided_by = actor.label
        row.decided_at = datetime.now(UTC)
        if instruction is not None and instruction.research_started_at is None:
            instruction.research_started_at = datetime.now(UTC)
            instruction.updated_at = func.now()
    session.add(row)
    await session.flush()
    await session.refresh(row)
    await case_uc.add_case_event(
        session,
        case,
        actor,
        "evidence",
        data={"evidence_id": str(row.public_id), "side": row.side, "status": row.status},
    )
    await case_uc.publish_case_event(
        session,
        "case.evidence_added",
        case,
        actor,
        evidence_id=str(row.public_id),
        side=row.side,
        status=row.status,
    )
    return row


def _require_decider(actor: Actor, case: Case) -> None:
    if not actor.can(Permission.CASE_DECIDE):
        case_uc.require_investigator(actor, case)


def _decision(
    row: CaseEvidence | CaseNoteProposal, actor: Actor, accept: bool, reason: str | None
) -> None:
    if row.status != ContributionStatus.PROPOSED.value:
        raise InvalidTransition(
            "Contribution already decided",
            code=ec.DOS_CONTRIBUTION_DECIDED,
            status=row.status,
        )
    reason = reason.strip()[:2000] if reason and reason.strip() else None
    if not accept and not reason:
        raise InvalidInput(
            "A reason is required to reject a contribution", code=ec.DOS_REASON_REQUIRED
        )
    row.status = (ContributionStatus.ACCEPTED if accept else ContributionStatus.REJECTED).value
    row.decided_by = actor.label
    row.decision_reason = reason
    row.decided_at = datetime.now(UTC)


async def decide_evidence(
    session: AsyncSession,
    actor: Actor,
    ref: CaseRef,
    evidence_public_id: uuid.UUID,
    *,
    accept: bool,
    reason: str | None = None,
) -> CaseEvidence:
    case = await case_uc.lock_case(session, actor, ref)
    _require_decider(actor, case)
    row = await session.scalar(
        select(CaseEvidence)
        .where(CaseEvidence.public_id == evidence_public_id, CaseEvidence.case_id == case.id)
        .with_for_update()
    )
    if row is None:
        raise NotFound("Evidence not found", code=ec.DOS_CONTRIBUTION_NOT_FOUND, case=case.short_id)
    _decision(row, actor, accept, reason)
    if accept:
        instruction = await _instruction(session, case)
        if instruction is not None and instruction.research_started_at is None:
            instruction.research_started_at = datetime.now(UTC)
            instruction.updated_at = func.now()
    await session.flush()
    await case_uc.add_case_event(
        session,
        case,
        actor,
        "evidence",
        reason=row.decision_reason,
        data={"evidence_id": str(row.public_id), "status": row.status},
    )
    await case_uc.publish_case_event(
        session,
        "case.evidence_decided",
        case,
        actor,
        evidence_id=str(row.public_id),
        status=row.status,
    )
    return row


# --- notes -----------------------------------------------------------------------------


async def propose_note(
    session: AsyncSession,
    actor: Actor,
    ref: CaseRef,
    *,
    text: str,
    lang: str,
    links: Sequence[str] = (),
    ai_assisted: bool = False,
    conflict_of_interest: str | None = None,
) -> CaseNoteProposal:
    """Propose the wording of the public context note (the investigator decides)."""
    actor.require(Permission.CASE_CONTRIBUTE)
    case = await case_uc.lock_case(session, actor, ref)
    if _status(case) not in OPEN_STATUSES:
        raise InvalidTransition("Notes are proposed on an open case", current=_status(case).value)
    body = text.strip()
    if not body or note_length(body) > NOTE_MAX_CHARS:
        raise InvalidInput(
            "A note has 1 to NOTE_MAX_CHARS characters",
            code=ec.DOS_BAD_EVIDENCE,
            max_chars=NOTE_MAX_CHARS,
        )
    lang = lang.strip().lower()
    if not _LANG.match(lang):
        raise InvalidInput("Language must be a 2-letter code", code=ec.DOS_BAD_EVIDENCE)
    checked = list(dict.fromkeys(u for u in (check_url(link) for link in links) if u))
    if len(checked) > MAX_LINKS:
        raise InvalidInput("Too many links", code=ec.DOS_BAD_EVIDENCE, max_links=MAX_LINKS)
    coi = _text(conflict_of_interest, "conflict_of_interest", required=False)
    await quotas.consume(session, actor, Quota.CONTRIBUTIONS_SUBMIT)
    row = CaseNoteProposal(
        case_id=case.id,
        text=body,
        lang=lang,
        links=checked,
        ai_assisted=ai_assisted,
        conflict_of_interest=coi,
        status=ContributionStatus.PROPOSED.value,
        contributed_by=actor.label,
        contributor_account_id=actor.account_id,
    )
    session.add(row)
    await session.flush()
    await session.refresh(row)
    await case_uc.add_case_event(
        session, case, actor, "note", data={"note_id": str(row.public_id), "status": row.status}
    )
    await case_uc.publish_case_event(
        session, "case.note_proposed", case, actor, note_id=str(row.public_id)
    )
    return row


async def decide_note(
    session: AsyncSession,
    actor: Actor,
    ref: CaseRef,
    note_public_id: uuid.UUID,
    *,
    accept: bool,
    reason: str | None = None,
) -> CaseNoteProposal:
    case = await case_uc.lock_case(session, actor, ref)
    _require_decider(actor, case)
    row = await session.scalar(
        select(CaseNoteProposal)
        .where(CaseNoteProposal.public_id == note_public_id, CaseNoteProposal.case_id == case.id)
        .with_for_update()
    )
    if row is None:
        raise NotFound("Note not found", code=ec.DOS_CONTRIBUTION_NOT_FOUND, case=case.short_id)
    _decision(row, actor, accept, reason)
    await session.flush()
    await case_uc.add_case_event(
        session,
        case,
        actor,
        "note",
        reason=row.decision_reason,
        data={"note_id": str(row.public_id), "status": row.status},
    )
    await case_uc.publish_case_event(
        session,
        "case.note_decided",
        case,
        actor,
        note_id=str(row.public_id),
        status=row.status,
    )
    return row


# --- edits and withdrawals by the contributor --------------------------------------------


def _require_contributor(actor: Actor, row: CaseEvidence | CaseNoteProposal, case: Case) -> None:
    own = (
        row.contributor_account_id is not None and row.contributor_account_id == actor.account_id
    ) or (row.contributor_account_id is None and row.contributed_by == actor.label)
    if not own:
        raise PermissionDenied(
            "Only the contributor can edit or withdraw this contribution",
            code=ec.DOS_NOT_CONTRIBUTOR,
            case=case.short_id,
        )
    if row.status == ContributionStatus.REJECTED.value:
        raise InvalidTransition(
            "A rejected or withdrawn contribution cannot change",
            code=ec.DOS_CONTRIBUTION_DECIDED,
            status=row.status,
        )


def _back_to_review(actor: Actor, case: Case, row: CaseEvidence | CaseNoteProposal) -> None:
    """An accepted contribution edited by someone else than the investigator goes back
    to review: the change was not checked."""
    by_investigator = actor.can(Permission.CASE_REVIEW) and case_uc.is_investigator(actor, case)
    if row.status == ContributionStatus.ACCEPTED.value and not by_investigator:
        row.status = ContributionStatus.PROPOSED.value
        row.decided_by = None
        row.decision_reason = None
        row.decided_at = None


async def _locked_evidence(session: AsyncSession, case: Case, public_id: uuid.UUID) -> CaseEvidence:
    row = await session.scalar(
        select(CaseEvidence)
        .where(CaseEvidence.public_id == public_id, CaseEvidence.case_id == case.id)
        .with_for_update()
    )
    if row is None:
        raise NotFound("Evidence not found", code=ec.DOS_CONTRIBUTION_NOT_FOUND, case=case.short_id)
    return row


async def _locked_note(session: AsyncSession, case: Case, public_id: uuid.UUID) -> CaseNoteProposal:
    row = await session.scalar(
        select(CaseNoteProposal)
        .where(CaseNoteProposal.public_id == public_id, CaseNoteProposal.case_id == case.id)
        .with_for_update()
    )
    if row is None:
        raise NotFound("Note not found", code=ec.DOS_CONTRIBUTION_NOT_FOUND, case=case.short_id)
    return row


async def edit_evidence(
    session: AsyncSession,
    actor: Actor,
    ref: CaseRef,
    evidence_public_id: uuid.UUID,
    *,
    changes: dict[str, Any],
) -> CaseEvidence:
    """The contributor corrects their own evidence (summary, quote, link, date, side,
    rank, flags). Accepted evidence edited by anyone but the investigator goes back to
    review. Only the names of the changed fields are traced."""
    case = await case_uc.lock_case(session, actor, ref)
    if _status(case) not in _EVIDENCE_STATUSES:
        raise InvalidTransition(
            "Evidence changes while the case is requested or investigated",
            current=_status(case).value,
        )
    row = await _locked_evidence(session, case, evidence_public_id)
    _require_contributor(actor, row, case)
    changed: list[str] = []
    for name, value in changes.items():
        if name == "side":
            try:
                value = EvidenceSide(value).value
            except ValueError:
                raise InvalidInput("Unknown evidence side", code=ec.DOS_BAD_EVIDENCE) from None
        elif name == "source_rank":
            try:
                value = SourceRank(value).value
            except ValueError:
                raise InvalidInput("Unknown source rank", code=ec.DOS_BAD_EVIDENCE) from None
        elif name == "summary":
            value = _text(value, "summary", required=True)
        elif name in ("quote", "conflict_of_interest"):
            value = _text(value, name, required=False)
        elif name == "url":
            value = check_url(value)
        elif name not in ("source_date", "competent", "stakeholder", "discriminating", "origin"):
            raise InvalidInput("Field not editable", code=ec.DOS_BAD_EVIDENCE, field=name)
        if getattr(row, name) != value:
            setattr(row, name, value)
            changed.append(name)
    if "url" in changed or "origin" in changed:
        row.origin = evidence_origin(row.url, changes.get("origin"))
    if changed:
        _back_to_review(actor, case, row)
        await session.flush()
        await case_uc.add_case_event(
            session,
            case,
            actor,
            "evidence",
            data={
                "evidence_id": str(row.public_id),
                "step": "edit",
                "changed": changed,
                "status": row.status,
            },
        )
        await case_uc.publish_case_event(
            session,
            "case.evidence_edited",
            case,
            actor,
            evidence_id=str(row.public_id),
            status=row.status,
        )
    return row


async def edit_note(
    session: AsyncSession,
    actor: Actor,
    ref: CaseRef,
    note_public_id: uuid.UUID,
    *,
    text: str | None = None,
    links: Sequence[str] | None = None,
) -> CaseNoteProposal:
    """The contributor rewrites their own note proposal (back to review if it was
    accepted and the editor is not the investigator)."""
    case = await case_uc.lock_case(session, actor, ref)
    if _status(case) not in OPEN_STATUSES:
        raise InvalidTransition("Notes change on an open case", current=_status(case).value)
    row = await _locked_note(session, case, note_public_id)
    _require_contributor(actor, row, case)
    changed: list[str] = []
    if text is not None:
        body = text.strip()
        if not body or note_length(body) > NOTE_MAX_CHARS:
            raise InvalidInput(
                "A note has 1 to NOTE_MAX_CHARS characters",
                code=ec.DOS_BAD_EVIDENCE,
                max_chars=NOTE_MAX_CHARS,
            )
        if body != row.text:
            row.text = body
            changed.append("text")
    if links is not None:
        checked = list(dict.fromkeys(u for u in (check_url(link) for link in links) if u))
        if len(checked) > MAX_LINKS:
            raise InvalidInput("Too many links", code=ec.DOS_BAD_EVIDENCE, max_links=MAX_LINKS)
        if checked != list(row.links or []):
            row.links = checked
            changed.append("links")
    if changed:
        _back_to_review(actor, case, row)
        await session.flush()
        await case_uc.add_case_event(
            session,
            case,
            actor,
            "note",
            data={"note_id": str(row.public_id), "step": "edit", "changed": changed},
        )
        await case_uc.publish_case_event(
            session, "case.note_edited", case, actor, note_id=str(row.public_id)
        )
    return row


async def _withdraw(
    session: AsyncSession,
    actor: Actor,
    case: Case,
    row: CaseEvidence | CaseNoteProposal,
    kind: str,
    reason: str | None,
) -> None:
    _require_contributor(actor, row, case)
    why = (reason or "").strip()[:1900]
    row.status = ContributionStatus.REJECTED.value
    row.decided_by = actor.label
    row.decision_reason = "Withdrawn by its contributor" + (f": {why}" if why else "")
    row.decided_at = datetime.now(UTC)
    await session.flush()
    key = "evidence_id" if kind == "evidence" else "note_id"
    await case_uc.add_case_event(
        session,
        case,
        actor,
        kind,
        reason=row.decision_reason,
        data={key: str(row.public_id), "step": "withdraw", "status": row.status},
    )
    await case_uc.publish_case_event(
        session, f"case.{kind}_withdrawn", case, actor, **{key: str(row.public_id)}
    )


async def _open_case(session: AsyncSession, actor: Actor, ref: CaseRef) -> Case:
    case = await case_uc.lock_case(session, actor, ref)
    if _status(case) not in OPEN_STATUSES:
        raise InvalidTransition("Contributions change on an open case", current=_status(case).value)
    return case


async def withdraw_evidence(
    session: AsyncSession,
    actor: Actor,
    ref: CaseRef,
    public_id: uuid.UUID,
    *,
    reason: str | None = None,
) -> CaseEvidence:
    """The contributor withdraws their own evidence: kept, marked ``rejected`` with the
    reason « withdrawn by its contributor »."""
    case = await _open_case(session, actor, ref)
    row = await _locked_evidence(session, case, public_id)
    await _withdraw(session, actor, case, row, "evidence", reason)
    return row


async def withdraw_note(
    session: AsyncSession,
    actor: Actor,
    ref: CaseRef,
    public_id: uuid.UUID,
    *,
    reason: str | None = None,
) -> CaseNoteProposal:
    """The contributor withdraws their own note proposal (kept, marked ``rejected``)."""
    case = await _open_case(session, actor, ref)
    row = await _locked_note(session, case, public_id)
    await _withdraw(session, actor, case, row, "note", reason)
    return row


# --- read ------------------------------------------------------------------------------


async def get_instruction(session: AsyncSession, actor: Actor, ref: CaseRef) -> InstructionView:
    """Framing, evidence and note proposals. Rejected rows and contributor identities
    are for ``cases:review`` holders; others see accepted rows and their own proposals."""
    actor.require(Permission.CASE_READ)
    case = await case_uc.get_case(session, actor, ref)
    reviewer = actor.can(Permission.CASE_REVIEW)
    instruction = await session.scalar(
        select(CaseInstruction).where(CaseInstruction.case_id == case.id)
    )
    ev_stmt = select(CaseEvidence).where(CaseEvidence.case_id == case.id).order_by(CaseEvidence.id)
    note_stmt = (
        select(CaseNoteProposal)
        .where(CaseNoteProposal.case_id == case.id)
        .order_by(CaseNoteProposal.id)
    )
    if not reviewer:
        account_id = actor.account_id
        ev_ok = [CaseEvidence.status == ContributionStatus.ACCEPTED.value]
        note_ok = [CaseNoteProposal.status == ContributionStatus.ACCEPTED.value]
        if account_id is not None:
            ev_ok.append(CaseEvidence.contributor_account_id == account_id)
            note_ok.append(CaseNoteProposal.contributor_account_id == account_id)
        ev_stmt = ev_stmt.where(or_(*ev_ok))
        note_stmt = note_stmt.where(or_(*note_ok))
    evidence = list((await session.scalars(ev_stmt)).all())
    notes = list((await session.scalars(note_stmt)).all())
    return InstructionView(case, instruction, evidence, notes, reviewer)


# --- AI --------------------------------------------------------------------------------


async def request_ai(session: AsyncSession, actor: Actor, ref: CaseRef) -> int | None:
    """Queue the automatic investigation of the case content. Its result comes back as
    a contribution (``assembly.open_draft_for_content``). ``None``: already queued."""
    from tower.core.models.ingestion import ContentItem
    from tower.core.usecases import drafts

    actor.require(Permission.FACTCHECK_AI_REQUEST)
    if not get_settings().fc_ai_investigations:
        raise Conflict("AI investigations are disabled", code=ec.FCK_AI_INVESTIGATIONS_DISABLED)
    case = await case_uc.lock_case(session, actor, ref)
    if _status(case) not in _EVIDENCE_STATUSES:
        raise InvalidTransition(
            "An AI investigation is requested on a requested or investigated case",
            current=_status(case).value,
        )
    platform: str | None = None
    external_id: str | None = None
    if case.content_id is not None:
        content = await session.get(ContentItem, case.content_id)
        if content is not None:
            platform, external_id = content.platform, content.external_id
    if platform is None and case.x_post_id is not None:
        platform, external_id = "x", str(case.x_post_id)
    if platform is None or external_id is None:
        raise InvalidInput(
            "The case has no content to investigate", code=ec.DOS_NO_CONTENT, case=case.short_id
        )
    result = await drafts.request_factcheck(
        session, actor, platform=platform, external_id=external_id
    )
    if not result.duplicate:  # a deduplicated request costs nothing
        await quotas.consume(session, actor, Quota.FACTCHECK_AI_REQUEST)
    await case_uc.add_case_event(
        session, case, actor, "ai_request", data={"duplicate": result.duplicate}
    )
    await case_uc.publish_case_event(
        session, "case.ai_requested", case, actor, duplicate=result.duplicate
    )
    return result.job_id
