"""Pure rules of the case circuit (docs/methodologie.md): no database."""

from __future__ import annotations

from datetime import date

import pytest

from tower.core.domain.cases import (
    CaseStatus,
    normalize_status,
    stored_values,
    transition_permission,
)
from tower.core.domain.errors import InvalidInput
from tower.core.domain.methodology import (
    DEFAULT_HYPOTHESES,
    EvidenceItem,
    OrientationTest,
    Risk,
    SourceRank,
    allowed_values,
    check_objection,
    chronology_warnings,
    evidence_origin,
    evidence_sufficient,
    framing_warnings,
    parse_framing,
    parse_orientation,
    parse_verdict,
    queue_score,
    require_orientation,
    verdict_problems,
)
from tower.core.domain.security import Permission

S = CaseStatus


def _verdict(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "veracity": "true",
        "context_need": "none",
        "context_types": [],
        "note": "The figure is right: 3.1% in 2025 according to the national statistics office.",
        "would_change": "A revision of the 2025 series by the statistics office.",
        "certainty": "established",
    }
    return base | overrides


def test_legacy_statuses_map_to_the_new_circuit() -> None:
    assert normalize_status("received") is S.REQUESTED
    assert normalize_status(S.IN_REVIEW) is S.INVESTIGATING
    assert normalize_status("validated") is S.PUBLISHED
    assert normalize_status("rejected") is S.CLOSED
    assert set(stored_values(S.PUBLISHED)) == {"published", "validated"}


def test_transition_permissions() -> None:
    assert transition_permission(S.REQUESTED, S.INVESTIGATING) is Permission.CASE_REVIEW
    assert transition_permission(S.REQUESTED, S.CLOSED) is Permission.QUEUE_MANAGE
    assert transition_permission(S.REVIEWING, S.PUBLISHED) is Permission.CASE_DECIDE
    assert transition_permission(S.RECEIVED, S.INVESTIGATING) is Permission.CASE_REVIEW


@pytest.mark.parametrize(
    "overrides",
    [
        {"veracity": "mostly_true"},  # five-level scale is gone
        {"veracity": "true", "context_need": "necessary", "context_types": ["cherry_picking"]},
        {"veracity": "misleading", "context_need": "necessary", "context_types": []},
        {"veracity": "misleading", "context_need": "useful", "context_types": ["causation"]},
        {"veracity": "unverifiable", "context_need": "none"},
        {"context_need": "useful", "context_types": []},
        {"context_types": ["satire"]},  # types without context
        {"note": "   "},
        {"note": "x" * 281},
        {"would_change": "?"},
        {"certainty": "somewhat"},
    ],
)
def test_incoherent_verdicts_are_refused(overrides: dict[str, object]) -> None:
    with pytest.raises(InvalidInput) as info:
        parse_verdict(**_verdict(**overrides))  # type: ignore[arg-type]
    assert info.value.code in ("TWR-DOS-015",)


def test_coherent_verdicts() -> None:
    misleading = parse_verdict(
        **_verdict(  # type: ignore[arg-type]
            veracity="misleading",
            context_need="necessary",
            context_types=["cherry_picking", "cherry_picking"],
        )
    )
    assert misleading.context_types == ("cherry_picking",)
    assert parse_verdict(**_verdict(context_need="useful", context_types=["definition"]))  # type: ignore[arg-type]
    assert parse_verdict(
        **_verdict(veracity="unverifiable", context_need="necessary", context_types=["developing"])  # type: ignore[arg-type]
    )


def test_orientation_check() -> None:
    partial = parse_orientation({"scope": True, "mirror": True})
    assert partial["sensitivity"] is False
    with pytest.raises(InvalidInput) as info:
        require_orientation(partial)
    assert info.value.code == "TWR-DOS-016"
    require_orientation(dict.fromkeys(partial, True))
    with pytest.raises(InvalidInput):
        parse_orientation({"vibes": True})


def test_framing_rules() -> None:
    framing = parse_framing(
        neutral_claim=" Unemployment fell in 2025 ",
        true_if="The official rate for 2025 is below 2024",
        false_if="The official rate for 2025 is equal or higher",
        intuition="Probably true",
    )
    assert framing.neutral_claim == "Unemployment fell in 2025"
    assert framing.hypotheses == DEFAULT_HYPOTHESES
    with pytest.raises(InvalidInput) as info:
        parse_framing(neutral_claim="x", true_if="", false_if="y", intuition="z")
    assert info.value.code == "TWR-DOS-011"
    with pytest.raises(InvalidInput):
        parse_framing(
            neutral_claim="x", true_if="a", false_if="b", intuition="c", hypotheses=["one"]
        )


def test_evidence_sufficiency() -> None:
    def item(rank: SourceRank, origin: str, **kw: bool) -> EvidenceItem:
        return EvidenceItem(
            rank=rank, origin=origin, stakeholder=kw.get("s", False), competent=kw.get("c", True)
        )

    assert evidence_sufficient([item(SourceRank.PRIMARY, "insee.fr")])
    assert not evidence_sufficient([item(SourceRank.PRIMARY, "gouv.fr", s=True)])
    assert not evidence_sufficient([item(SourceRank.PRIMARY, "who.int", c=False)])
    # Ten articles quoting the same wire are one source.
    assert not evidence_sufficient([item(SourceRank.PRESS, "afp"), item(SourceRank.PRESS, "afp")])
    assert evidence_sufficient([item(SourceRank.PRESS, "afp"), item(SourceRank.OFFICIAL, "oecd")])
    assert not evidence_sufficient([item(SourceRank.OTHER, "a"), item(SourceRank.OTHER, "b")])
    assert evidence_origin("https://www.Insee.fr/x", None) == "insee.fr"
    assert evidence_origin("https://a.org", " AFP ") == "afp"


def test_best_objection_is_written() -> None:
    with pytest.raises(InvalidInput) as info:
        check_objection("Nothing to add.")
    assert info.value.code == "TWR-DOS-019"
    assert check_objection("  The 2024 base year was revised upward in March.  ").startswith("The")


def test_queue_score_is_readable_and_blind_to_the_author() -> None:
    low = queue_score(request_count=1, reach=None, risk=Risk.NONE, age_hours=0, adjustment=0)
    high = queue_score(
        request_count=20, reach=1_000_000, risk=Risk.HEALTH, age_hours=500, adjustment=5
    )
    assert low.total < high.total
    assert high.age == 12.0  # capped at 72 hours
    assert high.risk == 25.0
    assert high.total == round(high.requests + high.reach + 25.0 + 12.0 + 5.0, 2)


def test_every_verdict_problem_is_reported_at_once() -> None:
    problems = verdict_problems(
        veracity="misleading",
        context_need="useful",
        context_types=["bogus"],
        note="",
        would_change="?",
        certainty="somewhat",
    )
    fields = [p["field"] for p in problems]
    assert set(fields) == {"certainty", "context_types", "context_need", "note", "would_change"}
    unknown_type = next(p for p in problems if p.get("values") == ["bogus"])
    assert "missing_baseline" in unknown_type["allowed"]  # type: ignore[operator]
    with pytest.raises(InvalidInput) as info:
        parse_verdict(**_verdict(certainty="somewhat", would_change="?"))  # type: ignore[arg-type]
    assert len(info.value.details["problems"]) == 2  # type: ignore[arg-type]
    values = allowed_values()
    assert values["context_need_by_veracity"]["misleading"] == ["necessary"]  # type: ignore[index]
    orientation = values["orientation"]
    assert isinstance(orientation, dict)
    assert set(orientation) == {t.value for t in OrientationTest}


def test_framing_and_chronology_warnings() -> None:
    claim = "En novembre 2026, plus de 10 000 migrants sont entrés aux Canaries"
    assert framing_warnings(claim, f"Vrai si {claim}", "Faux si le chiffre est inférieur")
    assert not framing_warnings(
        claim, "Le ministère compte plus de 10 000 arrivées du 1er au 30 novembre", "Moins"
    )
    post = date(2026, 11, 25)
    assert chronology_warnings(post, [date(2026, 11, 9)])  # gap 9/11 → 25/11
    assert not chronology_warnings(post, [date(2026, 11, 9), date(2026, 11, 24)])
    assert chronology_warnings(post, [])
    assert chronology_warnings(None, []) == []
