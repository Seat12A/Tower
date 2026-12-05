"""Case instruction: framing, evidence, note proposals, visibility, AI request."""

from __future__ import annotations

import uuid
from typing import Any

import httpx
import pytest
from sqlalchemy import select

from tower.core.db.database import Database
from tower.core.domain.errors import Conflict, InvalidInput, InvalidTransition, PermissionDenied
from tower.core.domain.security import Actor, Permission
from tower.core.models.auth import Account, AccountLink
from tower.core.models.cases import Case, CaseEvent, CaseInstruction
from tower.core.usecases import case_instruction as uc

from .actors import person
from .test_gate_factcheck import EDITOR as STAFF_EDITOR
from .test_gate_factcheck import bot, h

__all__ = ["bot"]

SERVICE = Actor.service("intercom", frozenset(Permission))
INVESTIGATOR_ID, CONTRIBUTOR_ID, OTHER_REVIEWER_ID, EDITOR_ID = 2001, 2002, 2003, 2004
INVESTIGATOR = person(INVESTIGATOR_ID, "reviewer", via=SERVICE)
CONTRIBUTOR = person(CONTRIBUTOR_ID, via=SERVICE, extra=frozenset({Permission.CASE_READ}))
OTHER_REVIEWER = person(OTHER_REVIEWER_ID, "reviewer", via=SERVICE)
EDITOR = person(EDITOR_ID, "editor", via=SERVICE)

FRAMING: dict[str, Any] = {
    "neutral_claim": "Unemployment doubled in one year",
    "true_if": "The official rate at least doubled between two annual readings",
    "false_if": "The official rate moved by less than a factor of two",
    "intuition": "Probably false: the rate looks stable",
    "hypotheses": [],
}
EVIDENCE: dict[str, Any] = {
    "side": "refutes",
    "summary": "The statistics office reports a stable 7.3 percent rate",
    "source_rank": "primary",
    "url": "https://www.insee.example/chomage",
}


async def make_case(
    db: Database,
    *,
    status: str = "investigating",
    investigator: int | None = INVESTIGATOR_ID,
    x_post_id: int | None = 1850000000000000042,
) -> uuid.UUID:
    async with db.transaction() as s:
        for account_id in (INVESTIGATOR_ID, CONTRIBUTOR_ID, OTHER_REVIEWER_ID, EDITOR_ID):
            if await s.get(Account, account_id) is None:
                s.add(Account(id=account_id))
        await s.flush()
        case = Case(
            kind="fact_check",
            status=status,
            opened_by="test",
            investigator_id=investigator,
            x_post_id=x_post_id,
        )
        s.add(case)
        await s.flush()
        await s.refresh(case)
        return case.public_id


async def frame(db: Database, case: uuid.UUID, **overrides: Any) -> None:
    async with db.transaction() as s:
        await uc.set_framing(s, INVESTIGATOR, case, **{**FRAMING, **overrides})


async def test_evidence_needs_framing_first(db: Database) -> None:
    case = await make_case(db)
    with pytest.raises(InvalidTransition) as exc:
        async with db.transaction() as s:
            await uc.add_evidence(s, INVESTIGATOR, case, **EVIDENCE)
    assert exc.value.code == "TWR-DOS-010"


async def test_framing_defaults_and_revision_needs_reason_after_research(db: Database) -> None:
    case = await make_case(db)
    async with db.transaction() as s:
        row = await uc.set_framing(s, INVESTIGATOR, case, **FRAMING)
        assert row.revisions == 0 and len(row.hypotheses) >= 2 and row.framed_by
    # Before research: a free rewrite, not counted as a revision.
    await frame(db, case, intuition="Maybe false")
    async with db.transaction() as s:
        ev = await uc.add_evidence(s, INVESTIGATOR, case, **EVIDENCE)
        assert ev.status == "accepted" and ev.decided_by is not None and ev.decided_at
    with pytest.raises(InvalidInput) as exc:
        await frame(db, case, intuition="Now I think otherwise")
    assert exc.value.code == "TWR-DOS-012"
    async with db.transaction() as s:
        row = await uc.set_framing(
            s, INVESTIGATOR, case, **{**FRAMING, "intuition": "Now otherwise"}, reason="New data"
        )
        assert row.revisions == 1 and row.research_started_at is not None
        await s.flush()
        events = (await s.scalars(select(CaseEvent).where(CaseEvent.kind == "framing"))).all()
        traced = [e for e in events if e.reason == "New data"]
        assert len(traced) == 1
        assert traced[0].data["before"]["intuition"] == "Maybe false"
        assert traced[0].data["after"]["intuition"] == "Now otherwise"


async def test_non_investigator_cannot_frame(db: Database) -> None:
    case = await make_case(db)
    with pytest.raises(PermissionDenied) as exc:
        async with db.transaction() as s:
            await uc.set_framing(s, OTHER_REVIEWER, case, **FRAMING)
    assert exc.value.code == "TWR-DOS-014"
    with pytest.raises(PermissionDenied):
        async with db.transaction() as s:
            await uc.set_framing(s, CONTRIBUTOR, case, **FRAMING)


async def test_contributor_evidence_is_proposed_then_decided(db: Database) -> None:
    case = await make_case(db)
    await frame(db, case)
    async with db.transaction() as s:
        ev = await uc.add_evidence(s, CONTRIBUTOR, case, **{**EVIDENCE, "origin": "Wire A"})
        assert ev.status == "proposed" and ev.contributor_account_id == CONTRIBUTOR_ID
        assert ev.origin == "wire a" and ev.decided_at is None
        evidence_id = ev.public_id
    async with db.transaction() as s:
        inst = await s.get(CaseInstruction, (await s.scalar(select(Case.id))))
        assert inst is not None and inst.research_started_at is None  # proposals do not start it
    async with db.transaction() as s:
        done = await uc.decide_evidence(s, INVESTIGATOR, case, evidence_id, accept=True)
        assert done.status == "accepted" and done.decided_by == INVESTIGATOR.label
    with pytest.raises(InvalidTransition) as exc:
        async with db.transaction() as s:
            await uc.decide_evidence(s, INVESTIGATOR, case, evidence_id, accept=False, reason="x")
    assert exc.value.code == "TWR-DOS-025"
    async with db.transaction() as s:
        inst = await s.get(CaseInstruction, (await s.scalar(select(Case.id))))
        assert inst is not None and inst.research_started_at is not None


async def test_reject_needs_reason(db: Database) -> None:
    case = await make_case(db)
    await frame(db, case)
    async with db.transaction() as s:
        ev = await uc.add_evidence(s, CONTRIBUTOR, case, **EVIDENCE)
        evidence_id = ev.public_id
    with pytest.raises(InvalidInput) as exc:
        async with db.transaction() as s:
            await uc.decide_evidence(s, INVESTIGATOR, case, evidence_id, accept=False)
    assert exc.value.code == "TWR-DOS-022"
    async with db.transaction() as s:
        row = await uc.decide_evidence(
            s, INVESTIGATOR, case, evidence_id, accept=False, reason="Source is a stakeholder"
        )
        assert row.status == "rejected" and row.decision_reason
    with pytest.raises(PermissionDenied):  # a contributor never decides
        async with db.transaction() as s:
            await uc.decide_evidence(s, CONTRIBUTOR, case, evidence_id, accept=True)


async def test_visibility_of_rejected_and_contributor_identity(db: Database) -> None:
    case = await make_case(db)
    await frame(db, case)
    ids: list[uuid.UUID] = []
    async with db.transaction() as s:
        for _ in range(2):
            ids.append((await uc.add_evidence(s, CONTRIBUTOR, case, **EVIDENCE)).public_id)
        await uc.propose_note(s, CONTRIBUTOR, case, text="Short note", lang="fr")
    async with db.transaction() as s:
        await uc.decide_evidence(s, INVESTIGATOR, case, ids[0], accept=False, reason="Weak")
    async with db.session() as s:
        stranger = await uc.get_instruction(s, OTHER_REVIEWER, case)
        assert stranger.can_see_contributors and len(stranger.evidence) == 2  # reviewer: all
    # A reader without cases:review sees accepted rows and its own proposals only.
    reader = person(2999, extra=frozenset({Permission.CASE_READ}), via=SERVICE)
    async with db.session() as s:
        view = await uc.get_instruction(s, reader, case)
        assert not view.can_see_contributors
        assert view.evidence == [] and view.notes == []
        mine = await uc.get_instruction(s, CONTRIBUTOR, case)
        assert not mine.can_see_contributors
        assert [e.public_id for e in mine.evidence] == ids  # own, rejected one included
        assert len(mine.notes) == 1


async def test_note_proposal_and_decision(db: Database) -> None:
    case = await make_case(db)
    with pytest.raises(InvalidInput):
        async with db.transaction() as s:
            await uc.propose_note(s, CONTRIBUTOR, case, text="Ok", lang="french")
    with pytest.raises(InvalidInput):
        async with db.transaction() as s:
            await uc.propose_note(s, CONTRIBUTOR, case, text="Ok", lang="fr", links=["ftp://x"])
    async with db.transaction() as s:
        note = await uc.propose_note(
            s, CONTRIBUTOR, case, text="A fair note", lang="FR", links=["https://a.example/x"]
        )
        assert note.status == "proposed" and note.lang == "fr"
        note_id = note.public_id
    async with db.transaction() as s:
        done = await uc.decide_note(s, INVESTIGATOR, case, note_id, accept=True)
        assert done.status == "accepted"


async def test_ai_request_without_content(db: Database) -> None:
    case = await make_case(db, x_post_id=None)
    with pytest.raises(InvalidInput) as exc:
        async with db.transaction() as s:
            await uc.request_ai(s, EDITOR, case)
    assert exc.value.code == "TWR-DOS-027"
    with pytest.raises(PermissionDenied):
        async with db.transaction() as s:
            await uc.request_ai(s, INVESTIGATOR, case)


async def test_ai_request_queues_one_job(db: Database) -> None:
    case = await make_case(db)
    async with db.transaction() as s:
        first = await uc.request_ai(s, EDITOR, case)
    async with db.transaction() as s:
        second = await uc.request_ai(s, EDITOR, case)
    assert first is not None and second is None  # deduplicated


async def test_ai_request_refused_when_disabled(
    db: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tower.core.config import get_settings

    case = await make_case(db)
    monkeypatch.setenv("TOWER_FC_AI_INVESTIGATIONS", "false")
    get_settings.cache_clear()
    try:
        with pytest.raises(Conflict) as exc:
            async with db.transaction() as s:
                await uc.request_ai(s, EDITOR, case)
        assert exc.value.code == "TWR-FCK-051"
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()


async def test_routes_round_trip(
    client: httpx.AsyncClient,
    bot: str,
    db: Database,
) -> None:
    async with db.session() as s:
        editor_account = await s.scalar(
            select(AccountLink.account_id).where(AccountLink.external_id == STAFF_EDITOR)
        )
    assert editor_account is not None
    async with db.transaction() as s:
        case = Case(
            kind="fact_check",
            status="investigating",
            opened_by="test",
            investigator_id=editor_account,
            x_post_id=1850000000000000042,
        )
        s.add(case)
        await s.flush()
        await s.refresh(case)
        short = case.short_id
    headers = h(bot, STAFF_EDITOR)
    base = f"/v1/cases/{short}"
    r = await client.post(f"{base}/evidence", json=EVIDENCE, headers=headers)
    assert r.status_code == 409 and r.json()["error"]["code"] == "TWR-DOS-010", r.text
    r = await client.put(f"{base}/framing", json=FRAMING, headers=headers)
    assert r.status_code == 200 and r.json()["revisions"] == 0, r.text
    r = await client.post(f"{base}/evidence", json=EVIDENCE, headers=headers)
    assert r.status_code == 201 and r.json()["status"] == "accepted", r.text
    r = await client.post(
        f"{base}/notes", json={"text": "Fair note", "lang": "fr"}, headers=headers
    )
    assert r.status_code == 201, r.text
    note_id = r.json()["id"]
    r = await client.post(
        f"{base}/notes/{note_id}/decision", json={"accept": False}, headers=headers
    )
    assert r.status_code == 422, r.text
    r = await client.get(f"{base}/instruction", headers=headers)
    body = r.json()
    assert r.status_code == 200 and body["framing"]["framed_by"]
    assert len(body["evidence"]) == 1 and len(body["notes"]) == 1
    assert body["evidence"][0]["contributed_by"] is not None  # editors review
    r = await client.post(f"{base}/ai-request", headers=headers)
    assert r.status_code == 202 and r.json()["duplicate"] is False, r.text


async def test_contributor_edits_and_withdraws_own_contributions(db: Database) -> None:
    case = await make_case(db)
    await frame(db, case)
    async with db.transaction() as s:
        ev = await uc.add_evidence(s, CONTRIBUTOR, case, **EVIDENCE)
        evidence_id = ev.public_id
        note = await uc.propose_note(s, CONTRIBUTOR, case, text="A fair note", lang="fr")
        note_id = note.public_id
    async with db.transaction() as s:
        await uc.decide_evidence(s, INVESTIGATOR, case, evidence_id, accept=True)
    with pytest.raises(PermissionDenied) as denied:
        async with db.transaction() as s:
            await uc.edit_evidence(s, OTHER_REVIEWER, case, evidence_id, changes={"quote": "x"})
    assert denied.value.code == "TWR-DOS-028"
    async with db.transaction() as s:
        edited = await uc.edit_evidence(
            s, CONTRIBUTOR, case, evidence_id, changes={"summary": "Stable 7.3 percent in 2026"}
        )
        assert edited.status == "proposed"  # accepted evidence edited goes back to review
    async with db.transaction() as s:
        again = await uc.edit_note(s, CONTRIBUTOR, case, note_id, text="A fairer note")
        assert again.text == "A fairer note"
    async with db.transaction() as s:
        gone = await uc.withdraw_note(s, CONTRIBUTOR, case, note_id, reason="duplicate")
        assert gone.status == "rejected" and gone.decision_reason is not None
        assert gone.decision_reason.startswith("Withdrawn by its contributor")
    with pytest.raises(InvalidTransition):
        async with db.transaction() as s:
            await uc.withdraw_note(s, CONTRIBUTOR, case, note_id)
    async with db.transaction() as s:
        steps = [(e.data or {}).get("step") for e in await s.scalars(select(CaseEvent))]
        assert "edit" in steps and "withdraw" in steps
