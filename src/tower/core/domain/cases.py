"""Case types and lifecycle.

A single kind exists for now: ``fact_check``. The former ``moderation`` kind was removed
(migration 0020 converted its rows). Each kind has its own transition graph, defined
here only. Refonte circuit (session 4): requested -> investigating -> reviewing ->
published, or closed.
"""

from __future__ import annotations

import re
from enum import StrEnum

from tower.core.domain import error_codes as ec
from tower.core.domain.errors import InvalidInput, InvalidTransition
from tower.core.domain.security import Permission

LEGACY_TOPICS: dict[str, str] = {
    "dossier.opened": "case.opened",
    "dossier.transitioned": "case.transitioned",
}
"""Topics published before the dossier -> case rename (expand step: still understood;
contract: drop once no stored event or client uses them)."""


def current_topic(topic: str) -> str:
    """Current name of a topic (a legacy name is translated)."""
    return LEGACY_TOPICS.get(topic, topic)


def with_legacy_topics(topics: list[str]) -> list[str]:
    """A topic filter completed with the old and new names of the renamed topics."""
    out = list(topics)
    for old, new in LEGACY_TOPICS.items():
        if old in out and new not in out:
            out.append(new)
        if new in out and old not in out:
            out.append(old)
    return out


class CaseKind(StrEnum):
    FACT_CHECK = "fact_check"


class CaseStatus(StrEnum):
    """Case statuses (docs/cases.md). The first five are the refonte circuit; the last
    four are legacy values (expand step), read as their ``LEGACY_STATUS`` equivalent and
    never written by new code."""

    REQUESTED = "requested"  # Demandé: in the single queue
    INVESTIGATING = "investigating"  # En instruction: an investigator holds it
    REVIEWING = "reviewing"  # En relecture: verdict submitted, waiting for review
    PUBLISHED = "published"  # Publié: verdict validated by an editor
    CLOSED = "closed"  # Classé: not investigated, or abandoned (reason recorded)
    RECEIVED = "received"  # legacy -> requested
    IN_REVIEW = "in_review"  # legacy -> investigating
    VALIDATED = "validated"  # legacy -> published (X link may be missing)
    REJECTED = "rejected"  # legacy -> closed


S = CaseStatus

LEGACY_STATUS: dict[CaseStatus, CaseStatus] = {
    S.RECEIVED: S.REQUESTED,
    S.IN_REVIEW: S.INVESTIGATING,
    S.VALIDATED: S.PUBLISHED,
    S.REJECTED: S.CLOSED,
}
"""Legacy statuses (migration 0023 rewrites stored rows; still read for safety)."""

CURRENT_STATUSES: tuple[CaseStatus, ...] = (
    S.REQUESTED,
    S.INVESTIGATING,
    S.REVIEWING,
    S.PUBLISHED,
    S.CLOSED,
)
OPEN_STATUSES = frozenset({S.REQUESTED, S.INVESTIGATING, S.REVIEWING})
"""A content with a case in one of these statuses gets no second case: a new request
joins the open one."""


def normalize_status(status: CaseStatus | str) -> CaseStatus:
    """The current status a stored value means (a legacy value is translated)."""
    value = CaseStatus(status)
    return LEGACY_STATUS.get(value, value)


def stored_values(status: CaseStatus) -> list[str]:
    """Stored values meaning ``status`` (itself and its legacy names), for filters."""
    current = normalize_status(status)
    return [current.value] + [old.value for old, new in LEGACY_STATUS.items() if new is current]


_EDITORIAL_FLOW: dict[CaseStatus, frozenset[CaseStatus]] = {
    S.REQUESTED: frozenset({S.INVESTIGATING, S.CLOSED}),
    S.INVESTIGATING: frozenset({S.REVIEWING, S.REQUESTED, S.CLOSED}),
    S.REVIEWING: frozenset({S.PUBLISHED, S.INVESTIGATING, S.CLOSED}),
    S.PUBLISHED: frozenset(),
    S.CLOSED: frozenset({S.REQUESTED}),
}

WORKFLOWS: dict[CaseKind, dict[CaseStatus, frozenset[CaseStatus]]] = {
    CaseKind.FACT_CHECK: _EDITORIAL_FLOW,
}

INITIAL_STATUS = S.REQUESTED

_PERMISSION: dict[tuple[CaseStatus, CaseStatus], Permission] = {
    (S.REQUESTED, S.INVESTIGATING): Permission.CASE_REVIEW,  # take the case
    (S.REQUESTED, S.CLOSED): Permission.QUEUE_MANAGE,  # remove from the queue
    (S.INVESTIGATING, S.REVIEWING): Permission.CASE_REVIEW,  # submit the verdict
    (S.INVESTIGATING, S.REQUESTED): Permission.CASE_REVIEW,  # hand the case back
    (S.INVESTIGATING, S.CLOSED): Permission.CASE_DECIDE,
    (S.REVIEWING, S.PUBLISHED): Permission.CASE_DECIDE,  # validate
    (S.REVIEWING, S.INVESTIGATING): Permission.CASE_REVIEW,  # send back for changes
    (S.REVIEWING, S.CLOSED): Permission.CASE_DECIDE,
    (S.CLOSED, S.REQUESTED): Permission.QUEUE_MANAGE,  # reopen
}

REASON_REQUIRED: frozenset[tuple[CaseStatus, CaseStatus]] = frozenset(
    {
        (S.REQUESTED, S.CLOSED),
        (S.INVESTIGATING, S.REQUESTED),
        (S.INVESTIGATING, S.CLOSED),
        (S.REVIEWING, S.INVESTIGATING),
        (S.REVIEWING, S.CLOSED),
        (S.CLOSED, S.REQUESTED),
    }
)
"""Transitions that move a case back or out: the reason is journaled (queue:manage)."""


def transition_permission(current: CaseStatus, target: CaseStatus) -> Permission:
    """Permission needed for ``current -> target`` (``CASE_DECIDE`` for an edge that
    does not exist: ``check_transition`` then refuses it anyway)."""
    return _PERMISSION.get(
        (normalize_status(current), normalize_status(target)), Permission.CASE_DECIDE
    )


_X_STATUS_URL = re.compile(
    r"^https://(?:www\.|mobile\.)?(?:x|twitter)\.com/[A-Za-z0-9_]{1,15}/status/(\d{1,20})(?:[/?#].*)?$"
)


def allowed_transitions(kind: CaseKind, current: CaseStatus) -> frozenset[CaseStatus]:
    return WORKFLOWS[kind][normalize_status(current)]


def is_terminal(kind: CaseKind, status: CaseStatus) -> bool:
    return not allowed_transitions(kind, status)


def check_transition(kind: CaseKind, current: CaseStatus, target: CaseStatus) -> None:
    allowed = allowed_transitions(kind, current)
    if target not in allowed:
        raise InvalidTransition(
            f"Transition not allowed for a case {kind}: {current} → {target}",
            kind=kind.value,
            current=normalize_status(current).value,
            target=target.value,
            allowed=sorted(s.value for s in allowed),
        )


def parse_publication_url(url: str) -> int:
    """Validate the team's X publication link and return the post ID."""
    match = _X_STATUS_URL.match(url.strip())
    if not match:
        raise InvalidInput(
            "Invalid X publication link (https://x.com/<account>/status/<id>)",
            code=ec.DOS_BAD_PUBLICATION_URL,
        )
    return int(match.group(1))
