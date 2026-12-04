"""Case discussions: simple messages, replies, reactions, moderation (pure rules).

The discussion feeds the investigation, it never replaces it: the verdict only changes
through evidence added to the case. A message body is Markdown, rendered by the clients;
mentions use ``<@account_id>`` (a person) and ``<#short_id>`` (a case). See
``docs/discussions.md``.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timedelta
from enum import StrEnum

from tower.core.domain import error_codes as ec
from tower.core.domain.errors import InvalidInput

MAX_BODY = 4000
MAX_REASON = 1000
MAX_MENTIONS = 20
"""Distinct people (and distinct cases) mentioned in one message; the rest is plain text."""
MAX_REACTIONS_PER_MESSAGE = 20
"""Distinct reactions on one message."""
MAX_CLOSURE = timedelta(days=365)
PAGE_MAX = 200

_LANG = re.compile(r"^[a-z]{2}$")
_ACCOUNT_MENTION = re.compile(r"<@(\d{1,18})>")
_CASE_MENTION = re.compile(r"<#([0-9a-fA-F]{6,8})>")
_SHORTCODE = re.compile(r"^:[a-z0-9_+\-]{1,30}:$")


class MessageStatus(StrEnum):
    VISIBLE = "visible"
    HIDDEN = "hidden"  # by a moderator, with a public reason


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


def account_mentions(body: str) -> list[int]:
    """Account ids mentioned as ``<@id>``, in order, without duplicates (capped)."""
    seen: list[int] = []
    for match in _ACCOUNT_MENTION.finditer(body):
        value = int(match.group(1))
        if value not in seen:
            seen.append(value)
        if len(seen) >= MAX_MENTIONS:
            break
    return seen


def case_mentions(body: str) -> list[str]:
    """Case short ids mentioned as ``<#short_id>`` (lower case, no duplicates, capped)."""
    seen: list[str] = []
    for match in _CASE_MENTION.finditer(body):
        value = match.group(1).lower()
        if value not in seen:
            seen.append(value)
        if len(seen) >= MAX_MENTIONS:
            break
    return seen


def clean_emoji(value: str) -> str:
    """A reaction: one emoji (a single grapheme of symbols, up to 16 code points, e.g.
    with skin tone or ZWJ sequence) or a ``:shortcode:``."""
    emoji = value.strip()
    if _SHORTCODE.match(emoji):
        return emoji
    if not 1 <= len(emoji) <= 16 or any(c.isspace() for c in emoji):
        raise InvalidInput("Invalid reaction", code=ec.DSC_BAD_REACTION)
    # Every code point must be a symbol, a joiner, a variation selector or a modifier:
    # no letters, digits or punctuation (a reaction is not a message).
    for char in emoji:
        category = unicodedata.category(char)
        if category in ("So", "Sk", "Mn", "Me", "Cf") or "\U0001f1e6" <= char <= "\U0001f1ff":
            continue
        raise InvalidInput("Invalid reaction", code=ec.DSC_BAD_REACTION)
    return emoji


def is_closed(closed_at: datetime | None, closed_until: datetime | None, now: datetime) -> bool:
    """A thread is closed from ``closed_at`` until ``closed_until`` (``None``: until
    reopened)."""
    if closed_at is None:
        return False
    return closed_until is None or closed_until > now
