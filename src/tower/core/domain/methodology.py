"""The methodology as product rules (docs/methodologie.md): framing, evidence, the four
verdicts with the context axis, the orientation check, review and the single queue.

Pure domain: standard library only. Values are stored as ``TEXT`` + ``CHECK``.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from urllib.parse import urlsplit

from tower.core.domain import error_codes as ec
from tower.core.domain.errors import InvalidInput
from tower.core.domain.factcheck.checks import NOTE_MAX_CHARS, note_length
from tower.core.domain.factcheck.values import ContextNeed, ContextType, Veracity

# --- verdicts ----------------------------------------------------------------------------

VERDICTS: tuple[Veracity, ...] = (
    Veracity.TRUE,  # Exact
    Veracity.MISLEADING,  # Trompeur
    Veracity.FALSE,  # Faux
    Veracity.UNVERIFIABLE,  # Invérifiable
)
"""The four verdicts (section 4). ``mostly_true`` stays readable on old verdicts only."""

ALLOWED_CONTEXT: dict[Veracity, frozenset[ContextNeed]] = {
    Veracity.TRUE: frozenset({ContextNeed.NONE, ContextNeed.USEFUL}),
    Veracity.MISLEADING: frozenset({ContextNeed.NECESSARY}),
    Veracity.FALSE: frozenset({ContextNeed.NONE, ContextNeed.USEFUL, ContextNeed.NECESSARY}),
    Veracity.UNVERIFIABLE: frozenset({ContextNeed.USEFUL, ContextNeed.NECESSARY}),
}
"""Coherence of the verdict and the context level (section 4, « Règles de cohérence »)."""


class Certainty(StrEnum):
    """Fixed uncertainty vocabulary (section 11): the same word always means the same."""

    ESTABLISHED = "established"
    VERY_LIKELY = "very_likely"
    LIKELY = "likely"
    UNCERTAIN = "uncertain"


class OrientationTest(StrEnum):
    """The six tests of the orientation check (section 6)."""

    SCOPE = "scope"
    REVERSE_HALF_TRUTH = "reverse_half_truth"
    SENSITIVITY = "sensitivity"
    FRAMING = "framing"
    MIRROR = "mirror"
    BEST_OBJECTION = "best_objection"


WOULD_CHANGE_MIN = 10
"""« Ce qui changerait ce verdict »: a real sentence, not a placeholder."""
OBJECTION_MIN = 20
"""The written best objection (test 6): a sentence, never « RAS »."""
TEXT_MAX = 4000
FACT_SHEET_MAX = 20000


@dataclass(frozen=True, slots=True)
class VerdictDraft:
    veracity: Veracity
    context_need: ContextNeed
    context_types: tuple[ContextType, ...]
    note: str
    would_change: str
    certainty: Certainty


def _bad(message: str, code: ec.ErrorCode = ec.DOS_BAD_VERDICT, **details: object) -> InvalidInput:
    return InvalidInput(message, code=code, **details)


def parse_verdict(
    *,
    veracity: str,
    context_need: str,
    context_types: Sequence[str],
    note: str,
    would_change: str,
    certainty: str,
) -> VerdictDraft:
    """Validate a verdict against the methodology rules; ``InvalidInput`` otherwise."""
    try:
        ver = Veracity(veracity)
        need = ContextNeed(context_need)
        cert = Certainty(certainty)
        types = tuple(dict.fromkeys(ContextType(t) for t in context_types))
    except ValueError as exc:
        raise _bad("Unknown verdict, context or certainty value", value=str(exc)[:80]) from None
    if ver not in VERDICTS:
        raise _bad("Four verdicts only: true, misleading, false, unverifiable", veracity=ver.value)
    if need not in ALLOWED_CONTEXT[ver]:
        raise _bad(
            "Context level not allowed with this verdict",
            veracity=ver.value,
            context_need=need.value,
            allowed=sorted(n.value for n in ALLOWED_CONTEXT[ver]),
        )
    if need is ContextNeed.NONE and types:
        raise _bad("A verdict without context has no context type")
    if need is not ContextNeed.NONE and not types:
        if ver is Veracity.MISLEADING:
            raise _bad("A misleading verdict must name its mechanism (a context type)")
        raise _bad("A context note names at least one context type")
    note = note.strip()
    if not note:
        raise _bad("A verdict always comes with a note")
    if note_length(note) > NOTE_MAX_CHARS:
        raise _bad("Note too long", max_chars=NOTE_MAX_CHARS, length=note_length(note))
    would_change = would_change.strip()
    if len(would_change) < WOULD_CHANGE_MIN:
        raise _bad("Say what would change this verdict", min_chars=WOULD_CHANGE_MIN)
    if len(would_change) > TEXT_MAX:
        raise _bad("Text too long", field="would_change", max_chars=TEXT_MAX)
    return VerdictDraft(ver, need, types, note, would_change, cert)


def parse_orientation(checks: Mapping[str, bool]) -> dict[str, bool]:
    """The six tests, normalized (unknown keys refused, missing ones unchecked)."""
    unknown = set(checks) - {t.value for t in OrientationTest}
    if unknown:
        raise _bad(
            "Unknown orientation test",
            code=ec.DOS_ORIENTATION_INCOMPLETE,
            tests=sorted(unknown)[:6],
        )
    return {t.value: bool(checks.get(t.value, False)) for t in OrientationTest}


def require_orientation(checks: Mapping[str, bool]) -> None:
    missing = [t.value for t in OrientationTest if not checks.get(t.value)]
    if missing:
        raise _bad(
            "The six orientation tests must all be checked",
            code=ec.DOS_ORIENTATION_INCOMPLETE,
            missing=missing,
        )


# --- framing ----------------------------------------------------------------------------

DEFAULT_HYPOTHESES: tuple[str, ...] = (
    "The claim is true",
    "The claim is false",
    "The claim is true but misleading",
    "The claim rests on an honest confusion (wrong figure, period or namesake)",
)
"""Competing hypotheses suggested when the investigator lists none (step 4)."""
MAX_HYPOTHESES = 12


@dataclass(frozen=True, slots=True)
class Framing:
    neutral_claim: str
    true_if: str
    false_if: str
    intuition: str
    hypotheses: tuple[str, ...]


def parse_framing(
    *,
    neutral_claim: str,
    true_if: str,
    false_if: str,
    intuition: str,
    hypotheses: Sequence[str] = (),
) -> Framing:
    """Steps 1, 2 and 4: neutral claim, truth conditions written before any research,
    the starting intuition and the competing hypotheses."""
    fields = {
        "neutral_claim": neutral_claim.strip(),
        "true_if": true_if.strip(),
        "false_if": false_if.strip(),
        "intuition": intuition.strip(),
    }
    for name, value in fields.items():
        if not value:
            raise _bad("Framing field required", code=ec.DOS_BAD_FRAMING, field=name)
        if len(value) > TEXT_MAX:
            raise _bad("Text too long", code=ec.DOS_BAD_FRAMING, field=name, max_chars=TEXT_MAX)
    hyps = tuple(dict.fromkeys(h.strip() for h in hypotheses if h.strip()))
    if len(hyps) > MAX_HYPOTHESES or any(len(h) > 500 for h in hyps):
        raise _bad("Too many or too long hypotheses", code=ec.DOS_BAD_FRAMING)
    if not hyps:
        hyps = DEFAULT_HYPOTHESES
    elif len(hyps) < 2:
        raise _bad("List at least two competing hypotheses", code=ec.DOS_BAD_FRAMING)
    return Framing(
        fields["neutral_claim"], fields["true_if"], fields["false_if"], fields["intuition"], hyps
    )


# --- evidence ---------------------------------------------------------------------------


class EvidenceSide(StrEnum):
    """« À charge » (against the claim) and « à décharge » (for the claim)."""

    REFUTES = "refutes"
    SUPPORTS = "supports"


class SourceRank(StrEnum):
    """Step 5, rank: primary > official or scientific > press reporting it > the rest."""

    PRIMARY = "primary"
    OFFICIAL = "official"
    PRESS = "press"
    OTHER = "other"


class ContributionStatus(StrEnum):
    PROPOSED = "proposed"
    ACCEPTED = "accepted"
    REJECTED = "rejected"


@dataclass(frozen=True, slots=True)
class EvidenceItem:
    """What the sufficiency rule needs from an accepted evidence row."""

    rank: SourceRank
    origin: str
    stakeholder: bool
    competent: bool


def evidence_origin(url: str | None, origin: str | None) -> str:
    """Independence key: two items with the same origin are one source (ten articles
    quoting the same wire are one). Defaults to the URL host without ``www.``."""
    if origin and origin.strip():
        return origin.strip().lower()[:200]
    if url:
        host = (urlsplit(url).hostname or "").lower()
        return host.removeprefix("www.") or url[:200]
    return ""


def check_url(url: str | None) -> str | None:
    if url is None or not url.strip():
        return None
    url = url.strip()
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname or len(url) > 2000:
        raise _bad("Evidence link must be an http(s) URL", code=ec.DOS_BAD_EVIDENCE)
    return url


def evidence_sufficient(items: Iterable[EvidenceItem]) -> bool:
    """Minimum for « Exact » as for « Faux »: one primary source, or two independent
    sources. A stakeholder or a source outside its competence does not count."""
    origins: set[str] = set()
    for item in items:
        if item.stakeholder or not item.competent:
            continue
        if item.rank is SourceRank.PRIMARY:
            return True
        if item.rank in (SourceRank.OFFICIAL, SourceRank.PRESS) and item.origin:
            origins.add(item.origin)
    return len(origins) >= 2


NEEDS_EVIDENCE = frozenset({Veracity.TRUE, Veracity.FALSE})


# --- review -----------------------------------------------------------------------------


class ReviewVerdict(StrEnum):
    APPROVE = "approve"
    REQUEST_CHANGES = "request_changes"


def check_objection(text: str) -> str:
    """Test 6 is written: the reviewer states the best objection in full."""
    text = text.strip()
    if len(text) < OBJECTION_MIN:
        raise _bad(
            "Write the best objection in full (test 6)",
            code=ec.DOS_BAD_REVIEW,
            min_chars=OBJECTION_MIN,
        )
    if len(text) > TEXT_MAX:
        raise _bad("Text too long", code=ec.DOS_BAD_REVIEW, max_chars=TEXT_MAX)
    return text


class CorrectionKind(StrEnum):
    """Public correction log (section 10)."""

    CLARIFICATION = "clarification"  # wording, link, date: the verdict does not move
    SUBSTANTIVE = "substantive"  # a fact of the note changes
    VERDICT_CHANGE = "verdict_change"  # the verdict itself changes


# --- the single queue -------------------------------------------------------------------


class Risk(StrEnum):
    """Public priority criterion (section 7): risk of harm, never the author's side."""

    NONE = "none"
    HEALTH = "health"
    SAFETY = "safety"
    ELECTIONS = "elections"
    DISASTER = "disaster"


RISK_WEIGHT: dict[Risk, float] = {
    Risk.NONE: 0.0,
    Risk.HEALTH: 25.0,
    Risk.SAFETY: 25.0,
    Risk.ELECTIONS: 25.0,
    Risk.DISASTER: 25.0,
}
REQUESTS_WEIGHT = 10.0
REACH_WEIGHT = 4.0
AGE_CAP_HOURS = 72.0
AGE_DIVISOR = 6.0  # +1 per 6 hours waiting, at most +12


@dataclass(frozen=True, slots=True)
class QueueScore:
    """A readable score, blind to the author: each part is shown with the total."""

    requests: float
    reach: float
    risk: float
    age: float
    adjustment: float

    @property
    def total(self) -> float:
        return round(self.requests + self.reach + self.risk + self.age + self.adjustment, 2)


def queue_score(
    *, request_count: int, reach: int | None, risk: Risk, age_hours: float, adjustment: int
) -> QueueScore:
    """Same formula as the SQL ordering of the queue (``usecases.case_queue``)."""
    return QueueScore(
        requests=round(REQUESTS_WEIGHT * math.log(1 + max(request_count, 0)), 2),
        reach=round(REACH_WEIGHT * math.log10(1 + max(reach or 0, 0)), 2),
        risk=RISK_WEIGHT[risk],
        age=round(min(max(age_hours, 0.0), AGE_CAP_HOURS) / AGE_DIVISOR, 2),
        adjustment=float(adjustment),
    )
