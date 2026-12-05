"""Case verdict: draft, submission, review, validation, bridge, corrections, public reads."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx
import pytest
from sqlalchemy import select

from tower.core.db.database import Database
from tower.core.domain import error_codes as ec
from tower.core.domain.cases import CaseStatus
from tower.core.domain.errors import DomainError, InvalidInput, InvalidTransition, PermissionDenied
from tower.core.domain.methodology import OrientationTest
from tower.core.domain.security import Actor, Permission
from tower.core.models.auth import Account, AccountLink
from tower.core.models.cases import (
    Case,
    CaseEvent,
    CaseEvidence,
    CaseInstruction,
    CaseReview,
    CaseVerdict,
)
from tower.core.models.events import Event
from tower.core.models.factcheck import (
    CaseClaimGroup,
    Claim,
    ClaimGroup,
    ContextNote,
    ContextNoteTranslation,
    Verdict,
)
from tower.core.models.ingestion import ContentItem
from tower.core.usecases import case_verdicts as uc
from tower.core.usecases import cases as case_uc

from .actors import person
from .test_gate_factcheck import EDITOR, REVIEWER, bot, h

__all__ = ["bot"]

ALL_TESTS = {t.value: True for t in OrientationTest}
EXT = "1860000000000000001"
OBJECTION = "The figure could come from a different period than the one quoted."


def fields(**over: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "veracity": "false",
        "context_need": "none",
        "context_types": [],
        "note": "The official series shows a stable rate.",
        "note_lang": "en",
        "links": ["https://insee.example/series"],
        "fact_sheet": "Sheet",
        "would_change": "A revised official series showing a doubling.",
        "certainty": "likely",
        "orientation": dict(ALL_TESTS),
    }
    base.update(over)
    return base


@dataclass(slots=True)
class Env:
    inv: Actor  # investigator (reviewer role)
    other: Actor  # second reviewer
    editor: Actor
    case: str
    case_id: int
    group_id: int | None


async def account(db: Database) -> int:
    async with db.transaction() as s:
        acc = Account()
        s.add(acc)
        await s.flush()
        return acc.id


async def build(
    db: Database,
    *,
    evidence: bool = True,
    framing: bool = True,
    group: bool = False,
    status: str = "investigating",
    risk: str = "none",
    ext: str = EXT,
    inv_id: int | None = None,
) -> Env:
    inv_id = inv_id or await account(db)
    other_id, editor_id = await account(db), await account(db)
    async with db.transaction() as s:
        content = ContentItem(
            platform="x",
            external_id=ext,
            text="Unemployment doubled in a year",
            lang="en",
            lang_confidence=0.99,
            useful_words=5,
            content_hash=bytes(32),
            simhash=int(ext) % 1000,
        )
        s.add(content)
        await s.flush()
        group_id: int | None = None
        if group:
            claim = Claim(
                lang_original="en",
                text_original="Unemployment doubled in a year",
                text_fr="Le chômage a doublé en un an",
                claim_type="statistic",
                verifiability=0.9,
                prompt_version="1",
            )
            s.add(claim)
            await s.flush()
            grp = ClaimGroup(representative_claim_id=claim.id, level="N3", state="investigating")
            s.add(grp)
            await s.flush()
            group_id = grp.id
        case = Case(
            kind="fact_check",
            status=status,
            x_post_id=int(ext),
            content_id=content.id,
            opened_by="system:test",
            risk=risk,
            investigator_id=inv_id,
        )
        s.add(case)
        await s.flush()
        await s.refresh(case)
        if group_id is not None:
            s.add(CaseClaimGroup(case_id=case.id, claim_group_id=group_id))
        if framing:
            s.add(
                CaseInstruction(
                    case_id=case.id,
                    neutral_claim="Unemployment doubled",
                    true_if="The series doubles",
                    false_if="The series is stable",
                    intuition="Probably false",
                    hypotheses=["a", "b"],
                    framed_by="test",
                )
            )
        if evidence:
            s.add(
                CaseEvidence(
                    case_id=case.id,
                    side="refutes",
                    summary="Official series",
                    url="https://insee.example/series",
                    source_rank="primary",
                    origin="insee.example",
                    status="accepted",
                    contributed_by="test",
                )
            )
        short = case.short_id
        case_pk = case.id
    return Env(
        inv=person(inv_id, "reviewer"),
        other=person(other_id, "reviewer"),
        editor=person(editor_id, "editor"),
        case=short,
        case_id=case_pk,
        group_id=group_id,
    )


async def draft(db: Database, env: Env, **over: Any) -> CaseVerdict:
    async with db.transaction() as s:
        return await uc.save_verdict(s, env.inv, env.case, **fields(**over))


async def submit(db: Database, env: Env) -> None:
    async with db.transaction() as s:
        await uc.submit_verdict(s, env.inv, env.case)


async def approve(db: Database, env: Env, who: Actor | None = None) -> None:
    async with db.transaction() as s:
        await uc.review_verdict(
            s,
            who or env.other,
            env.case,
            decision="approve",
            best_objection=OBJECTION,
            objection_answer="The note quotes the period explicitly.",
            orientation=dict(ALL_TESTS),
        )


async def validated(db: Database, env: Env, **over: Any) -> None:
    await draft(db, env, **over)
    await submit(db, env)
    await approve(db, env)
    async with db.transaction() as s:
        await uc.validate(s, env.editor, env.case)


async def case_status(db: Database, env: Env) -> str:
    async with db.session() as s:
        return str(await s.scalar(select(Case.status).where(Case.id == env.case_id)))


async def rows(db: Database, env: Env) -> list[CaseVerdict]:
    async with db.session() as s:
        return list(
            (
                await s.scalars(
                    select(CaseVerdict)
                    .where(CaseVerdict.case_id == env.case_id)
                    .order_by(CaseVerdict.version)
                )
            ).all()
        )


async def refused(coro: Any, exc: type[DomainError], code: ec.ErrorCode) -> None:
    with pytest.raises(exc) as info:
        await coro
    assert info.value.code == code.code


# --- draft ----------------------------------------------------------------------------------


async def test_incoherent_verdicts_are_refused(db: Database) -> None:
    env = await build(db)
    for over in (
        {"veracity": "misleading", "context_need": "necessary", "context_types": []},
        {"veracity": "misleading", "context_need": "useful", "context_types": ["cherry_picking"]},
        {"veracity": "true", "context_need": "necessary", "context_types": ["cherry_picking"]},
        {"veracity": "mostly_true"},
        {"note_lang": "french"},
    ):
        with pytest.raises(InvalidInput) as info:
            await draft(db, env, **over)
        assert info.value.code == ec.DOS_BAD_VERDICT.code, over
    assert await rows(db, env) == []


async def test_draft_needs_framing_and_investigator(db: Database) -> None:
    env = await build(db, framing=False)
    await refused(draft(db, env), InvalidInput, ec.DOS_FRAMING_REQUIRED)
    env = await build(db, ext="1860000000000000002")
    async with db.transaction() as s:
        with pytest.raises(PermissionDenied) as info:
            await uc.save_verdict(s, env.other, env.case, **fields())
    assert info.value.code == ec.DOS_NOT_INVESTIGATOR.code


async def test_draft_upsert_and_hidden_event(db: Database) -> None:
    env = await build(db)
    first = await draft(db, env)
    second = await draft(
        db, env, veracity="unverifiable", context_need="useful", context_types=["missing_baseline"]
    )
    assert first.version == second.version == 1 and first.public_id == second.public_id
    stored = await rows(db, env)
    assert len(stored) == 1 and stored[0].veracity == "unverifiable"
    async with db.session() as s:
        events = (await s.scalars(select(Event).where(Event.topic == "case.verdict_drafted"))).all()
    assert len(events) == 2
    for event in events:
        assert event.payload["version"] == 1 and "veracity" not in event.payload


async def test_submitted_verdict_cannot_be_edited(db: Database) -> None:
    env = await build(db)
    await draft(db, env)
    await submit(db, env)
    assert await case_status(db, env) == "reviewing"
    with pytest.raises(InvalidTransition):
        await draft(db, env)


# --- submission -----------------------------------------------------------------------------


async def test_submit_needs_a_draft_and_all_six_tests(db: Database) -> None:
    env = await build(db)
    await refused(submit(db, env), InvalidInput, ec.DOS_NO_VERDICT)
    partial = {**ALL_TESTS, "mirror": False}
    await draft(db, env, orientation=partial)  # partial checks are fine while drafting
    with pytest.raises(InvalidInput) as info:
        await submit(db, env)
    assert info.value.code == ec.DOS_ORIENTATION_INCOMPLETE.code
    assert info.value.details["missing"] == ["mirror"]
    assert await case_status(db, env) == "investigating"


@pytest.mark.parametrize("veracity", ["true", "false"])
async def test_insufficient_evidence_for_true_or_false(db: Database, veracity: str) -> None:
    env = await build(db, evidence=False)
    await draft(db, env, veracity=veracity)
    await refused(submit(db, env), InvalidInput, ec.DOS_INSUFFICIENT_EVIDENCE)
    # Two proposed (not accepted) items do not count either.
    async with db.transaction() as s:
        for n in (1, 2):
            s.add(
                CaseEvidence(
                    case_id=env.case_id,
                    side="refutes",
                    summary=f"Press {n}",
                    source_rank="press",
                    origin=f"press{n}.example",
                    status="proposed",
                    contributed_by="test",
                )
            )
    await refused(submit(db, env), InvalidInput, ec.DOS_INSUFFICIENT_EVIDENCE)
    async with db.transaction() as s:
        s.add_all(
            [
                CaseEvidence(
                    case_id=env.case_id,
                    side="refutes",
                    summary=f"Accepted {n}",
                    source_rank="press",
                    origin=f"other{n}.example",
                    status="accepted",
                    contributed_by="test",
                )
                for n in (1, 2)
            ]
        )
    await submit(db, env)
    assert await case_status(db, env) == "reviewing"


async def test_unverifiable_needs_no_evidence(db: Database) -> None:
    env = await build(db, evidence=False)
    await draft(
        db, env, veracity="unverifiable", context_need="useful", context_types=["missing_baseline"]
    )
    await submit(db, env)
    assert await case_status(db, env) == "reviewing"


# --- review ---------------------------------------------------------------------------------


async def test_drafter_cannot_review_or_validate(db: Database) -> None:
    env = await build(db)
    await draft(db, env)
    await submit(db, env)
    async with db.transaction() as s:
        with pytest.raises(PermissionDenied) as info:
            await uc.review_verdict(
                s,
                env.inv,
                env.case,
                decision="approve",
                best_objection=OBJECTION,
                objection_answer="Answered.",
                orientation=dict(ALL_TESTS),
            )
    assert info.value.code == ec.DOS_REVIEW_BY_DRAFTER.code
    # An editor who wrote the verdict cannot validate it, even after another approval.
    env2 = await build(db, ext="1860000000000000003")
    async with db.transaction() as s:
        case = await s.get(Case, env2.case_id)
        assert case is not None
        case.investigator_id = env2.editor.account_id
    async with db.transaction() as s:
        await uc.save_verdict(s, env2.editor, env2.case, **fields())
    async with db.transaction() as s:
        await uc.submit_verdict(s, env2.editor, env2.case)
    await approve(db, env2)
    async with db.transaction() as s:
        with pytest.raises(PermissionDenied) as info:
            await uc.validate(s, env2.editor, env2.case)
    assert info.value.code == ec.DOS_REVIEW_BY_DRAFTER.code


async def test_approve_needs_objection_answer_and_tests(db: Database) -> None:
    env = await build(db)
    await draft(db, env)
    await submit(db, env)

    async def review(**over: Any) -> None:
        args: dict[str, Any] = {
            "decision": "approve",
            "best_objection": OBJECTION,
            "objection_answer": "Answered.",
            "orientation": dict(ALL_TESTS),
        }
        args.update(over)
        async with db.transaction() as s:
            await uc.review_verdict(s, env.other, env.case, **args)

    await refused(review(best_objection="RAS"), InvalidInput, ec.DOS_BAD_REVIEW)
    await refused(review(objection_answer=None), InvalidInput, ec.DOS_BAD_REVIEW)
    await refused(review(decision="maybe"), InvalidInput, ec.DOS_BAD_REVIEW)
    await refused(
        review(orientation={**ALL_TESTS, "scope": False}),
        InvalidInput,
        ec.DOS_ORIENTATION_INCOMPLETE,
    )
    await refused(  # request_changes still needs the objection, and a comment
        review(decision="request_changes", best_objection="no"), InvalidInput, ec.DOS_BAD_REVIEW
    )
    await refused(review(decision="request_changes"), InvalidInput, ec.DOS_BAD_REVIEW)
    await review()  # nominal


async def test_request_changes_returns_to_investigating(db: Database) -> None:
    env = await build(db)
    await draft(db, env)
    await submit(db, env)
    async with db.transaction() as s:
        review = await uc.review_verdict(
            s,
            env.other,
            env.case,
            decision="request_changes",
            best_objection=OBJECTION,
            orientation={},
            comment="Cite the primary series, not the press.",
        )
    assert review.decision == "request_changes"
    assert await case_status(db, env) == "investigating"
    assert [r.status for r in await rows(db, env)] == ["draft"]
    await draft(db, env, note="Revised note citing the primary series.")  # editable again
    await submit(db, env)
    # The earlier request cannot validate the new submission: an approval is still needed.
    async with db.transaction() as s:
        with pytest.raises(InvalidInput) as info:
            await uc.validate(s, env.editor, env.case)
    assert info.value.code == ec.DOS_REVIEW_REQUIRED.code


async def test_send_back_by_transition_reverts_the_verdict_to_draft(db: Database) -> None:
    env = await build(db)
    await draft(db, env)
    await submit(db, env)
    async with db.transaction() as s:
        await case_uc.transition(
            s, env.inv, env.case, CaseStatus.INVESTIGATING, reason="Fix a figure."
        )
    assert await case_status(db, env) == "investigating"
    assert [r.status for r in await rows(db, env)] == ["draft"]
    async with db.transaction() as s:
        event = await s.scalar(
            select(CaseEvent)
            .where(CaseEvent.case_id == env.case_id, CaseEvent.to_status == "investigating")
            .order_by(CaseEvent.id.desc())
        )
    assert event is not None and event.data["verdict_reverted_to_draft"] == 1
    await draft(db, env, note="Corrected note.")  # editable again
    await submit(db, env)
    assert await case_status(db, env) == "reviewing"


async def test_editor_review_approves_and_publishes_in_one_action(db: Database) -> None:
    env = await build(db)
    await draft(db, env)
    await submit(db, env)

    async def review(who: Actor, **over: Any) -> None:
        args: dict[str, Any] = {
            "decision": "approve",
            "best_objection": OBJECTION,
            "objection_answer": "The note quotes the period explicitly.",
            "confirm_orientation": True,  # the six tests at once
            "publish": True,
        }
        args.update(over)
        async with db.transaction() as s:
            await uc.review_verdict(s, who, env.case, **args)

    await refused(review(env.other), PermissionDenied, ec.AUTH_FORBIDDEN)  # not an editor
    await refused(
        review(env.editor, decision="request_changes", comment="Fix it."),
        InvalidInput,
        ec.DOS_BAD_REVIEW,
    )
    assert await case_status(db, env) == "reviewing"  # nothing written by the refusals
    await review(env.editor)
    assert await case_status(db, env) == "published"
    (row,) = await rows(db, env)
    assert row.status == "published" and row.validated_by == env.editor.label
    async with db.session() as s:
        stored = await s.scalar(select(CaseReview.orientation))
    assert stored == ALL_TESTS


# --- validation, bridge ----------------------------------------------------------------------


async def test_validate_needs_an_approval(db: Database) -> None:
    env = await build(db)
    await draft(db, env)
    await submit(db, env)
    async with db.transaction() as s:
        with pytest.raises(InvalidInput) as info:
            await uc.validate(s, env.editor, env.case)
    assert info.value.code == ec.DOS_REVIEW_REQUIRED.code
    async with db.transaction() as s:  # a reviewer cannot validate
        with pytest.raises(PermissionDenied):
            await uc.validate(s, env.other, env.case)


async def test_validate_publishes_without_group(db: Database) -> None:
    env = await build(db)
    await validated(db, env, veracity="true")  # "Exact" is published like the others
    assert await case_status(db, env) == "published"
    (row,) = await rows(db, env)
    assert row.status == "published" and row.published_at is not None
    assert row.validated_by == env.editor.label and row.verdict_id is None
    async with db.session() as s:
        topics = set((await s.scalars(select(Event.topic))).all())
    assert {"case.reviewed", "case.transitioned"} <= topics
    assert "verdict.published" not in topics


async def test_validate_bridges_to_the_claim_group(db: Database) -> None:
    env = await build(db, group=True)
    assert env.group_id is not None
    async with db.transaction() as s:  # an older active pipeline verdict
        old = Verdict(
            claim_group_id=env.group_id,
            veracity="mostly_true",
            context_need="none",
            status="active",
        )
        s.add(old)
        await s.flush()
        group = await s.get(ClaimGroup, env.group_id)
        assert group is not None
        group.active_verdict_id = old.id
        group.state = "verified"
        old_id = old.id
    await validated(
        db, env, veracity="misleading", context_need="necessary", context_types=["cherry_picking"]
    )
    (row,) = await rows(db, env)
    assert row.verdict_id is not None
    async with db.session() as s:
        group = await s.get(ClaimGroup, env.group_id)
        assert group is not None
        assert group.active_verdict_id == row.verdict_id and group.state == "verified"
        new = await s.get(Verdict, row.verdict_id)
        assert new is not None and new.status == "active" and new.veracity == "misleading"
        assert new.validated_by == env.editor.label and new.expires_at is not None
        previous = await s.get(Verdict, old_id)
        assert previous is not None and previous.status == "superseded"
        note = await s.scalar(select(ContextNote).where(ContextNote.verdict_id == new.id))
        assert note is not None and note.status == "validated" and note.lang == "en"
        translation = await s.scalar(
            select(ContextNoteTranslation).where(ContextNoteTranslation.note_id == note.id)
        )
        assert translation is not None and translation.lang == "en"
        published = (await s.scalars(select(Event).where(Event.topic == "verdict.published"))).all()
    assert len(published) == 1 and published[0].payload["veracity"] == "misleading"
    assert published[0].payload["external_id"] == EXT


async def test_bridge_through_case_verdict_link(db: Database) -> None:
    """A case linked to its group only through ``Case.verdict_id`` is bridged too."""
    env = await build(db, group=True)
    assert env.group_id is not None
    async with db.transaction() as s:
        link = await s.scalar(select(CaseClaimGroup).where(CaseClaimGroup.case_id == env.case_id))
        assert link is not None
        await s.delete(link)
        seed = Verdict(
            claim_group_id=env.group_id, veracity="false", context_need="none", status="draft"
        )
        s.add(seed)
        await s.flush()
        case = await s.get(Case, env.case_id)
        assert case is not None
        case.verdict_id = seed.id
    await validated(db, env)
    (row,) = await rows(db, env)
    assert row.verdict_id is not None


# --- corrections ----------------------------------------------------------------------------


async def correct(db: Database, env: Env, **over: Any) -> CaseVerdict:
    args: dict[str, Any] = {"kind": "clarification", "reason": "Fixed a link."} | fields()
    args.update(over)
    async with db.transaction() as s:
        return await uc.correct(s, env.editor, env.case, **args)


async def test_correction_kinds(db: Database) -> None:
    env = await build(db, group=True)
    await validated(db, env)
    await refused(correct(db, env, reason="  "), InvalidInput, ec.DOS_REASON_REQUIRED)
    await refused(correct(db, env, kind="typo"), InvalidInput, ec.DOS_BAD_CORRECTION)
    # verdict_change must change the veracity; other kinds must keep it.
    await refused(correct(db, env, kind="verdict_change"), InvalidInput, ec.DOS_BAD_CORRECTION)
    await refused(
        correct(
            db,
            env,
            kind="substantive",
            veracity="unverifiable",
            context_need="useful",
            context_types=["missing_baseline"],
        ),
        InvalidInput,
        ec.DOS_BAD_CORRECTION,
    )
    await refused(
        correct(db, env, orientation={**ALL_TESTS, "mirror": False}),
        InvalidInput,
        ec.DOS_ORIENTATION_INCOMPLETE,
    )
    clarification = await correct(db, env, note="The official series shows a stable rate (2023).")
    assert clarification.version == 2 and clarification.correction_kind == "clarification"
    assert clarification.verdict_id is not None  # bridged again
    changed = await correct(
        db,
        env,
        kind="verdict_change",
        veracity="unverifiable",
        context_need="useful",
        context_types=["missing_baseline"],
        reason="The series was withdrawn.",
    )
    assert changed.version == 3
    stored = await rows(db, env)
    assert [(r.version, r.status) for r in stored] == [
        (1, "superseded"),
        (2, "superseded"),
        (3, "published"),
    ]
    assert stored[2].correction_of_id == stored[1].id
    async with db.session() as s:
        corrected = (await s.scalars(select(Event).where(Event.topic == "case.corrected"))).all()
    assert [e.payload["kind"] for e in corrected] == ["clarification", "verdict_change"]
    assert corrected[1].payload["previous_veracity"] == "false"
    assert corrected[1].payload["veracity"] == "unverifiable"


async def test_correction_needs_published_case_and_editor(db: Database) -> None:
    env = await build(db)
    await refused(correct(db, env), InvalidTransition, ec.DOS_INVALID_TRANSITION)
    await validated(db, env)
    async with db.transaction() as s:
        with pytest.raises(PermissionDenied):
            await uc.correct(s, env.other, env.case, kind="clarification", reason="x", **fields())


async def test_corrections_log_is_public(db: Database) -> None:
    env = await build(db)
    await validated(db, env)
    await correct(db, env, reason="Clarified the period.")
    await correct(
        db,
        env,
        kind="verdict_change",
        veracity="unverifiable",
        context_need="useful",
        context_types=["missing_baseline"],
        reason="Series withdrawn.",
    )
    anon = person(9999)  # base role only
    async with db.session() as s:
        log = await uc.list_corrections(s, anon)
        page = await uc.list_corrections(s, anon, limit=1)
        older = await uc.list_corrections(s, anon, before=page[0].public_id)
    assert [(e.version, e.kind) for e in log] == [(3, "verdict_change"), (2, "clarification")]
    assert log[0].case_short_id == env.case and log[0].previous_veracity == "false"
    assert log[0].veracity == "unverifiable" and log[0].reason == "Series withdrawn."
    assert len(page) == 1 and [e.version for e in older] == [2]


# --- reads ----------------------------------------------------------------------------------


async def test_proposed_verdict_is_masked_for_base_reader(db: Database) -> None:
    env = await build(db)
    await draft(
        db, env, veracity="misleading", context_need="necessary", context_types=["cherry_picking"]
    )
    base = person(9001, extra=frozenset({Permission.CASE_READ}))
    async with db.session() as s:
        masked = await uc.get_verdict_view(s, base, env.case)
        team = await uc.get_verdict_view(s, env.other, env.case)
    assert masked.published is None and masked.open is None and masked.reviews == []
    assert masked.under_investigation is True and masked.team is False
    assert team.open is not None and team.open.veracity == "misleading" and team.team is True


async def test_published_case_is_readable_and_premortem_flag(db: Database) -> None:
    env = await build(db, risk="health")
    await validated(db, env)
    anon = person(9002)
    async with db.session() as s:
        view = await uc.get_verdict_view(s, anon, env.case)
        team = await uc.get_verdict_view(s, env.other, env.case)
    assert view.published is not None and view.published.veracity == "false"
    assert view.open is None and view.reviews == [] and view.under_investigation is False
    assert view.premortem_suggested is True
    assert [r.decision for r in team.reviews] == ["approve"]


async def test_factcheck_status_three_states(db: Database) -> None:
    anon = Actor.anonymous()
    team = person(9004, "reviewer")

    async def status(actor: Actor, ext: str = EXT) -> dict[str, Any]:
        async with db.session() as s:
            return await uc.factcheck_status(s, actor, platform="x", external_id=ext)

    unknown = await status(anon, "1860000000000000999")
    assert unknown == {"status": "unverified", "case": None, "veracity": None}
    env = await build(db)
    assert await status(anon) == {"status": "in_progress", "case": None, "veracity": None}
    assert (await status(team))["case"] == env.case  # the team sees the open case
    await validated(db, env)
    assert await status(anon) == {"status": "verified", "case": env.case, "veracity": "false"}
    await build(db, ext="1860000000000000004", status="closed")
    assert (await status(anon, "1860000000000000004"))["status"] == "unverified"


# --- HTTP -----------------------------------------------------------------------------------


async def test_http_flow(client: httpx.AsyncClient, db: Database, bot: str) -> None:
    async with db.session() as s:
        inv_account = await s.scalar(
            select(AccountLink.account_id).where(AccountLink.external_id == REVIEWER)
        )
    assert inv_account is not None
    env = await build(db, inv_id=inv_account)
    base = f"/v1/cases/{env.case}"

    # The case is not public yet.
    assert (await client.get(f"{base}/verdict")).status_code == 404
    body = fields()
    r = await client.put(f"{base}/verdict", json=body, headers=h(bot, REVIEWER))
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "draft" and r.json()["version"] == 1
    assert (
        await client.put(f"{base}/verdict", json={**body, "x": 1}, headers=h(bot, REVIEWER))
    ).status_code == 422
    r = await client.post(f"{base}/verdict/submit", json={}, headers=h(bot, REVIEWER))
    assert r.status_code == 200 and r.json()["status"] == "reviewing"

    review = {
        "decision": "approve",
        "best_objection": OBJECTION,
        "objection_answer": "Answered.",
        "orientation": ALL_TESTS,
    }
    r = await client.post(f"{base}/reviews", json=review, headers=h(bot, REVIEWER))
    assert r.status_code == 403 and r.json()["error"]["code"] == ec.DOS_REVIEW_BY_DRAFTER.code
    await add_staff_second(db)
    r = await client.post(f"{base}/reviews", json=review, headers=h(bot, SECOND))
    assert r.status_code == 201 and r.json()["premortem_suggested"] is False
    r = await client.post(f"{base}/validate", json={}, headers=h(bot, EDITOR))
    assert r.status_code == 200 and r.json()["status"] == "published"

    r = await client.get(f"{base}/verdict")  # anonymous reader
    assert r.status_code == 200
    out = r.json()
    assert out["published"]["veracity"] == "false" and out["open"] is None
    assert out["published"]["drafted_by"] is None and out["reviews"] == []
    r = await client.post(
        f"{base}/corrections",
        json={**body, "kind": "clarification", "reason": "Fixed a link."},
        headers=h(bot, EDITOR),
    )
    assert r.status_code == 201 and r.json()["version"] == 2


SECOND = 1003


async def add_staff_second(db: Database) -> None:
    from tower.core.usecases.accounts import provision_discord

    async with db.transaction() as s:
        acc, _ = await provision_discord(s, SECOND, actor_label="test")
        from tower.core.models.auth import AccountRole, Role

        role_id = await s.scalar(select(Role.id).where(Role.name == "Reviewers"))
        s.add(AccountRole(account_id=acc.id, role_id=role_id))


async def test_readiness_reports_everything_and_tracks_revisions(db: Database) -> None:
    from tower.core.models.cases import CaseEvent
    from tower.core.usecases import case_readiness

    env = await build(db, evidence=False)
    async with db.session() as s:
        empty = await case_readiness.verdict_readiness(s, env.inv, env.case)
    assert empty["role"] == "investigator" and not empty["ready"]
    assert {b["field"] for b in empty["blocking"]} == {"verdict"}
    assert empty["checklist"]["orientation"] == "0/6"
    async with db.session() as s:
        dry = await case_readiness.verdict_readiness(
            s,
            env.inv,
            env.case,
            draft=fields(veracity="true", context_types=["nope"], orientation={"scope": True}),
        )
    blocked = {b["field"] for b in dry["blocking"]}
    assert blocked == {"context_types", "orientation", "evidence"}
    assert not any("other way" in w for w in dry["warnings"])  # no accepted evidence yet
    async with db.transaction() as s:
        await uc.save_verdict(s, env.inv, env.case, **fields())
    async with db.transaction() as s:
        await uc.save_verdict(
            s,
            env.inv,
            env.case,
            **fields(
                veracity="misleading", context_need="necessary", context_types=["cherry_picking"]
            ),
        )
    async with db.session() as s:
        events = (
            await s.scalars(
                select(CaseEvent)
                .where(CaseEvent.case_id == env.case_id, CaseEvent.kind == "verdict")
                .order_by(CaseEvent.id)
            )
        ).all()
        progress = await case_readiness.case_progress(s, env.inv, env.case)
    assert [e.data["revision"] for e in events] == [1, 2]
    assert "veracity" in events[1].data["changed"] and "misleading" not in str(events[1].data)
    assert progress["role"] == "investigator" and progress["checklist"]["verdict_draft"] == "draft"
