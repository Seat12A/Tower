"""The methodology as product rules (docs/methodologie.md): framing, evidence, the four
verdicts with the context axis, the orientation check, review and the single queue.

Pure domain: standard library only. Values are stored as ``TEXT`` + ``CHECK``.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from enum import StrEnum
from typing import Any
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


CONTEXT_TYPE_HELP: dict[ContextType, str] = {
    ContextType.OUTDATED: "Old figure or information presented as current",
    ContextType.RECYCLED_MEDIA: "Authentic media reused for another, later event",
    ContextType.MANIPULATED_MEDIA: "Edited, cut or generated media",
    ContextType.CHERRY_PICKING: "Period, sample or comparison point chosen to fit",
    ContextType.MISSING_BASELINE: "Absolute number without its denominator or rate",
    ContextType.QUOTE_INTEGRITY: "Truncated, misattributed or invented quote",
    ContextType.MISREPRESENTED_SOURCE: "The cited source does not say that",
    ContextType.CAUSATION: "Correlation presented as causation",
    ContextType.DEFINITION: "Ambiguous or shifting definition (unemployment, immigrant...)",
    ContextType.SCOPE: "Figure of another territory or population applied here",
    ContextType.PROCEDURE: "Procedure under way presented as completed",
    ContextType.SCIENTIFIC_UNCERTAINTY: "Isolated study or preprint shown as consensus",
    ContextType.SATIRE: "Satirical origin taken literally",
    ContextType.MISSING_EVENT_CONTEXT: "Exact fact without its circumstances",
    ContextType.DEVELOPING: "Situation under way, facts not established",
}
"""One line per context type (docs/factcheck/contexte.md), for API clients and the MCP."""

CERTAINTY_HELP: dict[Certainty, str] = {
    Certainty.ESTABLISHED: "Primary source or converging independent sources, no serious doubt",
    Certainty.VERY_LIKELY: "Strong evidence, a minor gap remains (e.g. no primary source)",
    Certainty.LIKELY: "The evidence leans one way but is incomplete",
    Certainty.UNCERTAIN: "The evidence does not settle the question",
}

ORIENTATION_HELP: dict[OrientationTest, str] = {
    OrientationTest.SCOPE: (
        "Scope: does the note answer the claim, and only the claim? Remove what goes "
        "beyond it: a true but off-topic fact is an editorial choice."
    ),
    OrientationTest.REVERSE_HALF_TRUTH: (
        "Reverse half-truth: does OUR note omit a fact that would change the meaning of "
        "what it says? Apply to the note the test applied to the post."
    ),
    OrientationTest.SENSITIVITY: (
        "Sensitivity: would another reasonable choice (period, indicator, comparison "
        "point, source) change the conclusion? Say so in the note, or be more cautious."
    ),
    OrientationTest.FRAMING: (
        "Framing: does the note define the problem, assign a cause, pass a moral "
        "judgement or recommend something beyond what the evidence establishes?"
    ),
    OrientationTest.MIRROR: (
        "Mirror: with the same facts and the actors swapped (other party, country, camp), "
        "would we write the same verdict, with the same tone and detail?"
    ),
    OrientationTest.BEST_OBJECTION: (
        "Best objection: what is the strongest objection an informed person disagreeing "
        "with the note could make? Is it based on an exact, relevant fact missing from "
        "the note? Integrate it, or write in the case why it changes nothing."
    ),
}

CHRONOLOGY_BEFORE_DAYS = 15
CHRONOLOGY_AFTER_DAYS = 3
"""Events to search around the post date (J-15 to J+3): what happened between the latest
evidence and the post can change the verdict."""


def allowed_values() -> dict[str, object]:
    """Every closed value of a verdict, with the coherence rules, for clients."""
    return {
        "veracity": [v.value for v in VERDICTS],
        "context_need": [n.value for n in ContextNeed],
        "context_need_by_veracity": {
            v.value: sorted(n.value for n in ALLOWED_CONTEXT[v]) for v in VERDICTS
        },
        "context_types": {t.value: CONTEXT_TYPE_HELP.get(t, "") for t in ContextType},
        "certainty": {c.value: CERTAINTY_HELP[c] for c in Certainty},
        "orientation": {t.value: ORIENTATION_HELP[t] for t in OrientationTest},
        "note_max_chars": NOTE_MAX_CHARS,
        "would_change_min_chars": WOULD_CHANGE_MIN,
    }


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


def verdict_problems(
    *,
    veracity: str,
    context_need: str,
    context_types: Sequence[str],
    note: str,
    would_change: str,
    certainty: str,
) -> list[dict[str, object]]:
    """Every methodology problem of a verdict at once (``field``, ``message`` and, for a
    closed value, ``allowed``). Empty: the verdict is valid."""
    problems: list[dict[str, object]] = []

    def add(field: str, message: str, **details: object) -> None:
        problems.append({"field": field, "message": message, **details})

    ver: Veracity | None = None
    need: ContextNeed | None = None
    if veracity in {v.value for v in Veracity}:
        ver = Veracity(veracity)
    if ver not in VERDICTS:
        add(
            "veracity",
            "Four verdicts only: true, misleading, false, unverifiable",
            value=str(veracity)[:40],
            allowed=[v.value for v in VERDICTS],
        )
        ver = None
    try:
        need = ContextNeed(context_need)
    except ValueError:
        add(
            "context_need",
            "Unknown context level",
            value=str(context_need)[:40],
            allowed=[n.value for n in ContextNeed],
        )
    try:
        Certainty(certainty)
    except ValueError:
        add(
            "certainty",
            "Unknown certainty word",
            value=str(certainty)[:40],
            allowed=[c.value for c in Certainty],
        )
    known = {t.value for t in ContextType}
    unknown = [str(t)[:40] for t in context_types if t not in known]
    if unknown:
        add(
            "context_types",
            "Unknown context type",
            values=unknown[:6],
            allowed=sorted(known),
        )
    if ver is not None and need is not None and need not in ALLOWED_CONTEXT[ver]:
        add(
            "context_need",
            "Context level not allowed with this verdict",
            veracity=ver.value,
            context_need=need.value,
            allowed=sorted(n.value for n in ALLOWED_CONTEXT[ver]),
        )
    if need is ContextNeed.NONE and context_types:
        add("context_types", "A verdict without context has no context type")
    if need is not None and need is not ContextNeed.NONE and not context_types:
        if ver is Veracity.MISLEADING:
            add(
                "context_types",
                "A misleading verdict must name its mechanism (a context type)",
                allowed=sorted(known),
            )
        else:
            add("context_types", "A context note names at least one context type")
    clean_note = note.strip()
    if not clean_note:
        add("note", "A verdict always comes with a note")
    elif note_length(clean_note) > NOTE_MAX_CHARS:
        add("note", "Note too long", max_chars=NOTE_MAX_CHARS, length=note_length(clean_note))
    clean_change = would_change.strip()
    if len(clean_change) < WOULD_CHANGE_MIN:
        add("would_change", "Say what would change this verdict", min_chars=WOULD_CHANGE_MIN)
    elif len(clean_change) > TEXT_MAX:
        add("would_change", "Text too long", max_chars=TEXT_MAX)
    return problems


def parse_verdict(
    *,
    veracity: str,
    context_need: str,
    context_types: Sequence[str],
    note: str,
    would_change: str,
    certainty: str,
) -> VerdictDraft:
    """Validate a verdict against the methodology rules. ``InvalidInput`` otherwise: its
    message is the first problem, ``details.problems`` lists them all."""
    problems = verdict_problems(
        veracity=veracity,
        context_need=context_need,
        context_types=context_types,
        note=note,
        would_change=would_change,
        certainty=certainty,
    )
    if problems:
        first = {k: v for k, v in problems[0].items() if k not in ("message", "field")}
        raise InvalidInput(
            str(problems[0]["message"]), code=ec.DOS_BAD_VERDICT, **first, problems=problems
        )
    return VerdictDraft(
        Veracity(veracity),
        ContextNeed(context_need),
        tuple(dict.fromkeys(ContextType(t) for t in context_types)),
        note.strip(),
        would_change.strip(),
        Certainty(certainty),
    )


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


ORIENTATION_NOTE_MAX = 1000


def parse_orientation_notes(notes: Mapping[str, str]) -> dict[str, str]:
    """Written answers to the orientation tests (unknown tests refused, empty dropped)."""
    unknown = set(notes) - {t.value for t in OrientationTest}
    if unknown:
        raise _bad(
            "Unknown orientation test",
            code=ec.DOS_ORIENTATION_INCOMPLETE,
            tests=sorted(unknown)[:6],
        )
    out: dict[str, str] = {}
    for test in OrientationTest:
        text = str(notes.get(test.value) or "").strip()
        if len(text) > ORIENTATION_NOTE_MAX:
            raise _bad("Text too long", field=f"orientation_notes.{test.value}", max_chars=1000)
        if text:
            out[test.value] = text
    return out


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


_WORD = re.compile(r"\w+", re.UNICODE)
_SAME_WORDING = 0.7


def _words(text: str) -> set[str]:
    return {w for w in _WORD.findall(text.casefold()) if len(w) > 2}


def framing_warnings(claim: str | None, true_if: str, false_if: str) -> list[str]:
    """Advice on the truth conditions (never blocking): a condition that only repeats
    the claim does not say what to check."""
    warnings: list[str] = []
    claim_words = _words(claim or "")
    for name, text in (("true_if", true_if), ("false_if", false_if)):
        words = _words(text)
        if claim_words and words:
            overlap = len(words & claim_words) / len(words | claim_words)
            if overlap >= _SAME_WORDING:
                warnings.append(
                    f"{name} repeats the claim: split it into checkable sub-conditions "
                    "(date or period, figure and indicator, actor, action) and name the "
                    "expected source"
                )
    return warnings


def chronology_warnings(post_date: date | None, evidence_dates: Iterable[date]) -> list[str]:
    """Evidence must cover the days before the post: what happened between the latest
    evidence and the post date can change the verdict (window J-15 to J+3)."""
    if post_date is None:
        return []
    dates = sorted(evidence_dates)
    start = post_date - timedelta(days=CHRONOLOGY_BEFORE_DAYS)
    end = post_date + timedelta(days=CHRONOLOGY_AFTER_DAYS)
    window = f"{start.isoformat()} to {end.isoformat()}"
    if not dates:
        return [
            f"No dated evidence: give each evidence its source date and search the events "
            f"from {window}"
        ]
    latest_before = max((d for d in dates if d <= post_date), default=None)
    if latest_before is None or (post_date - latest_before).days > 3:
        last = latest_before.isoformat() if latest_before else "none"
        return [
            f"Gap before the post: latest evidence dated {last}, post dated "
            f"{post_date.isoformat()}. Search what happened from {window}"
        ]
    return []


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


# --- note lint (MCP lint_note) -----------------------------------------------------------

CERTAINTY_WORDS: dict[str, dict[Certainty, tuple[str, ...]]] = {
    "fr": {
        Certainty.ESTABLISHED: ("établi", "établie", "établis", "établies"),
        Certainty.VERY_LIKELY: ("très probable", "très probablement"),
        Certainty.LIKELY: ("probable", "probablement"),
        Certainty.UNCERTAIN: ("incertain", "incertaine", "incertains", "incertaines"),
    },
    "en": {
        Certainty.ESTABLISHED: ("established",),
        Certainty.VERY_LIKELY: ("very likely",),
        Certainty.LIKELY: ("likely",),
        Certainty.UNCERTAIN: ("uncertain",),
    },
}
"""Fixed uncertainty vocabulary of docs/methodologie.md (section 11), by note language."""

_VAGUE: dict[str, tuple[str, ...]] = {
    "fr": (
        "il semblerait", "il semble", "selon certains", "certains disent", "certains affirment",
        "certains contestent", "des doutes existent", "on dit que", "il paraît",
    ),
    "en": (
        "it seems", "it would seem", "some say", "some claim", "some argue", "doubts exist",
        "reportedly", "allegedly",
    ),
}  # fmt: skip
"""Attributions without who, on what basis and with what weight (section 11)."""

_OFF_SCALE: dict[str, tuple[str, ...]] = {
    "fr": ("peut-être", "vraisemblablement", "sans doute", "possiblement", "certainement"),
    "en": ("maybe", "perhaps", "probably", "possibly", "presumably", "certainly"),
}
"""Uncertainty words outside the fixed scale."""

_PERSON_LABELS: dict[str, tuple[str, ...]] = {
    "fr": ("complotiste", "conspirationniste", "propagande", "propagandiste", "menteur"),
    "en": ("conspiracy theorist", "propaganda", "propagandist", "liar"),
}
"""Judgements on people (section 5, rule 7): never in a note."""

_YEAR = re.compile(r"\b(?:19|20)\d{2}\b")


def _phrase(text: str, phrase: str) -> bool:
    return re.search(r"(?<![\w-])" + re.escape(phrase) + r"(?![\w-])", text) is not None


def lint_note(
    note: str,
    lang: str,
    *,
    certainty: str | None = None,
    veracity: str | None = None,
    links: Sequence[str] = (),
) -> dict[str, Any]:
    """Writing check of a public note, nothing stored: length (errors) and the writing
    rules of the method (warnings: vague attributions, words off the uncertainty scale or
    disagreeing with ``certainty``, judgements on people, no date, no source link)."""
    errors: list[str] = []
    warnings: list[str] = []
    length = note_length(note)
    if not note.strip():
        errors.append("The note is empty")
    if length > NOTE_MAX_CHARS:
        errors.append(f"{length} characters, {NOTE_MAX_CHARS} at most (links not counted)")
    bad_links = [u for u in links if not re.match(r"^https?://\S+$", u)]
    if bad_links:
        errors.append("Links must be http(s) addresses: " + ", ".join(bad_links[:3]))
    key = lang.lower()[:2]
    text = note.lower().replace("’", "'")
    vague = [p for p in _VAGUE.get(key, ()) if _phrase(text, p)]
    if vague:
        warnings.append(
            "Vague attribution (" + ", ".join(vague) + "): say who, on what basis and with "
            "what weight"
        )
    off = [w for w in _OFF_SCALE.get(key, ()) if _phrase(text, w)]
    if off:
        warnings.append(
            "Uncertainty word(s) off the fixed scale ("
            + ", ".join(off)
            + "): use "
            + ", ".join(w[0] for w in CERTAINTY_WORDS.get(key, CERTAINTY_WORDS["en"]).values())
        )
    used: list[Certainty] = []
    rest = text
    # Longest words first: "très probable" is not also counted as "probable".
    scale = CERTAINTY_WORDS.get(key, {})
    for level, words in sorted(scale.items(), key=lambda kv: -max(len(w) for w in kv[1])):
        for word in sorted(words, key=len, reverse=True):
            if _phrase(rest, word):
                used.append(level)
                rest = re.sub(r"(?<![\w-])" + re.escape(word) + r"(?![\w-])", " ", rest)
    if certainty and used and any(level.value != certainty for level in used):
        others = sorted({level.value for level in used if level.value != certainty})
        warnings.append(
            f"The note uses the word(s) of {', '.join(others)} while the certainty is {certainty}"
        )
    if veracity == Veracity.UNVERIFIABLE.value and Certainty.ESTABLISHED in used:
        warnings.append("An unverifiable verdict cannot call the facts established")
    labels = [w for w in _PERSON_LABELS.get(key, ()) if _phrase(text, w)]
    if labels:
        warnings.append(
            "Judgement on people (" + ", ".join(labels) + "): describe the facts instead"
        )
    if not _YEAR.search(note):
        warnings.append("No date: say when the note is true (a figure can change)")
    if not links and "http://" not in text and "https://" not in text:
        warnings.append("No source link")
    if key not in CERTAINTY_WORDS:
        warnings.append(f"Wording rules are only checked in fr and en, not {key}")
    return {
        "ok": not errors,
        "length": length,
        "max": NOTE_MAX_CHARS,
        "errors": errors,
        "warnings": warnings,
    }
