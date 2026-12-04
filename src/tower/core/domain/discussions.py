"""Case discussions: typed messages, team responses, moderation (pure rules).

The discussion feeds the investigation, it never replaces it: no vote, no score, a
chronological thread filtered by kind. Objections of method and correction requests
must receive a reasoned answer from the team (``cases:respond``). See
``docs/discussions.md``.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from enum import StrEnum

from tower.core.domain import error_codes as ec
from tower.core.domain.errors import InvalidInput
from tower.core.domain.methodology import EvidenceSide

MAX_BODY = 4000
MAX_REASON = 1000
MAX_URL = 2000
MAX_SLOW_MODE_S = 3600
"""Slow mode: at most one message per account per hour on a thread."""
MAX_CLOSURE = timedelta(days=30)
"""A closure is temporary: at most 30 days (renewable)."""
PAGE_MAX = 200

_LANG = re.compile(r"^[a-z]{2}$")


class MessageKind(StrEnum):
    QUESTION = "question"
    REFUTES = "refutes"  # « élément à charge » (against the claim)
    SUPPORTS = "supports"  # « élément à décharge » (for the claim)
    METHOD_OBJECTION = "method_objection"
    CORRECTION_REQUEST = "correction_request"
    COMMENT = "comment"


RESPONDABLE = frozenset({MessageKind.METHOD_OBJECTION, MessageKind.CORRECTION_REQUEST})
"""Kinds that require a reasoned answer from the team."""

EVIDENCE_SIDE = {
    MessageKind.REFUTES: EvidenceSide.REFUTES,
    MessageKind.SUPPORTS: EvidenceSide.SUPPORTS,
}
"""Kinds that can be transferred to the case as evidence (when sourced)."""

OPEN_WHEN_CLOSED = frozenset({MessageKind.CORRECTION_REQUEST})
"""A closed thread still accepts correction requests."""


class MessageStatus(StrEnum):
    VISIBLE = "visible"
    HIDDEN = "hidden"  # by a moderator, with a public reason


class ResponseDecision(StrEnum):
    PENDING = "pending"
    ACCEPTED = "accepted"  # the case is (or will be) corrected
    REJECTED = "rejected"  # with the reason


class ReportReason(StrEnum):
    ATTACK = "attack"  # against the post author, contributors or the team
    OFF_TOPIC = "off_topic"
    SPAM = "spam"
    CAMP_CALL = "camp_call"  # call to rally a side
    OTHER = "other"


class ReportStatus(StrEnum):
    OPEN = "open"
    UPHELD = "upheld"  # the message is hidden
    DISMISSED = "dismissed"


def clean_text(value: str | None, *, field: str, limit: int, required: bool = True) -> str | None:
    """Stripped text within ``limit`` characters (``None`` when optional and empty)."""
    text = (value or "").strip()
    if not text:
        if required:
            raise InvalidInput(f"{field} is required", code=ec.DSC_BAD_MESSAGE, field=field)
        return None
    if len(text) > limit:
        raise InvalidInput(
            f"{field} is too long", code=ec.DSC_BAD_MESSAGE, field=field, limit=limit
        )
    return text


def clean_lang(value: str) -> str:
    lang = value.strip().lower()
    if not _LANG.match(lang):
        raise InvalidInput("Invalid language", code=ec.DSC_BAD_MESSAGE, field="lang")
    return lang


def clean_url(value: str | None) -> str | None:
    url = clean_text(value, field="source_url", limit=MAX_URL, required=False)
    if url is not None and not url.lower().startswith(("https://", "http://")):
        raise InvalidInput("Invalid source URL", code=ec.DSC_BAD_MESSAGE, field="source_url")
    return url


def parse_kind(value: str) -> MessageKind:
    try:
        return MessageKind(value)
    except ValueError:
        raise InvalidInput(
            "Unknown message kind", code=ec.DSC_BAD_MESSAGE, kind=value[:40]
        ) from None


def is_closed(closed_at: datetime | None, closed_until: datetime | None, now: datetime) -> bool:
    """A thread is closed from ``closed_at`` until ``closed_until`` (if set)."""
    if closed_at is None:
        return False
    return closed_until is None or closed_until > now


def slow_mode_wait(last_post_at: datetime | None, slow_mode_s: int, now: datetime) -> int:
    """Seconds to wait before the next message on the thread (0: can post now)."""
    if slow_mode_s <= 0 or last_post_at is None:
        return 0
    remaining = (last_post_at + timedelta(seconds=slow_mode_s) - now).total_seconds()
    return max(0, int(remaining + 0.999))
