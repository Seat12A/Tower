"""Assembly use cases (E10): open the review case of a draft, store machine translations."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from tower.core.domain.cases import CaseKind
from tower.core.domain.errors import Conflict
from tower.core.domain.factcheck.urls import content_url
from tower.core.domain.factcheck.values import TranslationOrigin
from tower.core.domain.methodology import ContributionStatus
from tower.core.domain.platforms import Platform
from tower.core.domain.security import Actor, Permission
from tower.core.events.outbox import publish
from tower.core.factcheck import names
from tower.core.models.cases import Case, CaseNoteProposal
from tower.core.models.factcheck import (
    CaseClaimGroup,
    Claim,
    ClaimGroup,
    ContextNote,
    ContextNoteTranslation,
    Investigation,
    Verdict,
)
from tower.core.models.ingestion import ContentItem
from tower.core.usecases import cases as case_uc

__all__ = ["N4_PRIORITY", "open_draft", "open_draft_for_content", "store_machine_translations"]

N4_PRIORITY = 50
_TITLE_MAX = 200


async def open_draft(
    session: AsyncSession, actor: Actor, verdict: Verdict, investigation: Investigation
) -> Case:
    """Open the ``fact_check`` case of a draft verdict, link it to the claim group and
    the content, mark the verdict as drafted (it now counts in the daily quota) and publish
    ``draft.ready``. The caller holds the quota lock when the quota matters."""
    content = (
        await session.get(ContentItem, investigation.content_id)
        if investigation.content_id is not None
        else None
    )
    return await open_draft_for_content(session, actor, verdict, content)


async def open_draft_for_content(
    session: AsyncSession, actor: Actor, verdict: Verdict, content: ContentItem | None
) -> Case:
    """``open_draft`` without an investigation (manual notes)."""
    actor.require(Permission.CASE_CREATE)
    if verdict.drafted_at is not None:
        raise Conflict("The draft already has a case", draft_id=str(verdict.public_id))
    group = await session.get(ClaimGroup, verdict.claim_group_id)
    if group is None:  # pragma: no cover (foreign key)
        raise Conflict("Claim group missing", group_id=verdict.claim_group_id)
    claim = await session.get(Claim, group.representative_claim_id)
    if claim is None:  # pragma: no cover (foreign key)
        raise Conflict("Representative claim missing", group_id=group.id)
    x_post_id = (
        int(content.external_id)
        if content is not None and content.platform == Platform.X.value
        else None
    )
    content_key = content.id if content is not None and x_post_id is None else None
    # An open case of the same content absorbs the draft as a contribution: the model
    # result never replaces the investigator's work nor decides a verdict.
    existing = await case_uc.find_open_case(session, x_post_id, content_key)
    case = await case_uc.open_case(
        session,
        actor,
        kind=CaseKind.FACT_CHECK,
        x_post_id=x_post_id,
        content_id=content_key,
        title=claim.text_fr[:_TITLE_MAX],
        priority=N4_PRIORITY if group.level == "N4" else 0,
    )
    if content is not None and case.content_id is None:
        case.content_id = content.id
    if case.verdict_id is None:
        case.verdict_id = verdict.id
    await session.execute(
        pg_insert(CaseClaimGroup)
        .values(case_id=case.id, claim_group_id=group.id)
        .on_conflict_do_nothing()
    )
    if existing is not None:
        await _propose_draft_note(session, actor, case, verdict)
    verdict.drafted_at = datetime.now(UTC)
    verdict.updated_at = func.now()
    await session.flush()
    await publish(
        session,
        names.DRAFT_READY,
        {
            "draft_id": str(verdict.public_id),
            "case_id": str(case.public_id),
            "case_short_id": case.short_id,
            "group_id": str(group.public_id),
            "level": group.level,
            "veracity": verdict.veracity,
            "context_need": verdict.context_need,
            "confidence": verdict.confidence,
            "platform": content.platform if content is not None else None,
            "external_id": content.external_id if content is not None else None,
            "url": (
                content_url(content.platform, content.external_id) if content is not None else None
            ),
        },
        aggregate_type="verdict",
        aggregate_id=str(verdict.public_id),
        actor=actor.label,
    )
    return case


async def _propose_draft_note(
    session: AsyncSession, actor: Actor, case: Case, verdict: Verdict
) -> None:
    """The draft's note as an AI-assisted proposal on an already open case."""
    note = await session.scalar(
        select(ContextNote).where(ContextNote.verdict_id == verdict.id).order_by(ContextNote.id)
    )
    text = note.text if note is not None else f"AI draft: {verdict.veracity}"
    session.add(
        CaseNoteProposal(
            case_id=case.id,
            text=text,
            lang=note.lang if note is not None else "fr",
            links=list(note.links) if note is not None else [],
            ai_assisted=True,
            status=ContributionStatus.PROPOSED.value,
            contributed_by=actor.label,
            contributor_account_id=None,
        )
    )
    await case_uc.add_case_event(
        session, case, actor, "note", data={"ai_assisted": True, "draft": str(verdict.public_id)}
    )


async def store_machine_translations(
    session: AsyncSession,
    actor: Actor,
    *,
    note_id: int,
    items: Sequence[tuple[str, str, str | None]],
) -> int:
    """Upsert machine translations ``(lang, text, fact_sheet)`` of a note. A ``human`` or
    ``original`` row is never overwritten. Returns the number of rows written."""
    actor.require(Permission.FACTCHECK_AI_REQUEST)
    written = 0
    for lang, text, fact_sheet in items:
        stmt = pg_insert(ContextNoteTranslation).values(
            note_id=note_id,
            lang=lang,
            text=text,
            fact_sheet=fact_sheet,
            origin=TranslationOrigin.MACHINE.value,
        )
        upsert = stmt.on_conflict_do_update(
            index_elements=[ContextNoteTranslation.note_id, ContextNoteTranslation.lang],
            set_={
                "text": stmt.excluded.text,
                "fact_sheet": stmt.excluded.fact_sheet,
                "updated_at": func.now(),
            },
            where=ContextNoteTranslation.origin == TranslationOrigin.MACHINE.value,
        ).returning(ContextNoteTranslation.id)
        if (await session.execute(upsert)).first() is not None:
            written += 1
    return written
