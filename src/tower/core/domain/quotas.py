"""Daily per-account quotas: catalog, default limits, trust tiers and limit maths.

Pure functions (standard library only). Storage and enforcement live in
``tower.core.usecases.quotas``.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from enum import StrEnum

from tower.core.domain import error_codes as ec
from tower.core.domain.errors import InvalidInput


class Quota(StrEnum):
    CASES_CREATE = "cases.create"
    FACTCHECK_AI_REQUEST = "factcheck.ai_request"
    DISCUSSIONS_POST = "discussions.post"
    CONTRIBUTIONS_SUBMIT = "contributions.submit"
    MCP_CALLS = "mcp.calls"
    CITATIONS_CHECK = "citations.check"
    SIGNUPS_IP = "signups.ip"
    EMAIL_LINKS = "auth.email_links"  # sign-in links sent, per network (keyed IP hash)
    FACTOR_FAILURES = "auth.factor_failures"  # failed second factors, per account


INTERNAL_QUOTAS = frozenset({Quota.SIGNUPS_IP, Quota.EMAIL_LINKS, Quota.FACTOR_FAILURES})
"""Counted per network or per security event, not per role: limits come from settings."""


DEFAULT_LIMITS: dict[Quota, int] = {
    Quota.CASES_CREATE: 10,
    Quota.FACTCHECK_AI_REQUEST: 3,
    Quota.DISCUSSIONS_POST: 50,
    Quota.CONTRIBUTIONS_SUBMIT: 20,
    Quota.MCP_CALLS: 500,
    Quota.CITATIONS_CHECK: 100,
    Quota.SIGNUPS_IP: 5,
    Quota.EMAIL_LINKS: 20,
    Quota.FACTOR_FAILURES: 10,
}
"""Daily limit of a fully trusted account (factor 1.0) holding no role override."""

MAX_LIMIT = 1_000_000
_TIERS = (0.25, 0.5, 1.0)
_NEW_DAYS = 7
_YOUNG_DAYS = 30
_TRUSTED_CONTRIBUTIONS = 5


def tier_factor(
    account_age_days: float, *, strong_link: bool, accepted_contributions: int = 0
) -> float:
    """Trust factor applied to the base limit: young accounts get a fraction of it.

    Age < 7 days: 0.25, < 30 days: 0.5, else 1.0. A strong link (linked X or Discord
    account) and 5+ accepted contributions each bump one tier up (capped at 1.0).
    """
    tier = 0 if account_age_days < _NEW_DAYS else 1 if account_age_days < _YOUNG_DAYS else 2
    tier += int(strong_link) + int(accepted_contributions >= _TRUSTED_CONTRIBUTIONS)
    return _TIERS[min(tier, len(_TIERS) - 1)]


def effective_limit(role_limits: Iterable[int | None], default: int, factor: float) -> int:
    """Highest role limit (or ``default``) scaled by ``factor``; 0 means disabled."""
    given = [v for v in role_limits if v is not None]
    base = max(given) if given else default
    if base <= 0:
        return 0
    return max(1, math.floor(base * factor))


def validate_limits(raw: Mapping[str, object]) -> dict[str, int]:
    """Check a ``{quota name: daily limit}`` map (0 disables the quota)."""
    known = {q.value for q in Quota if q not in INTERNAL_QUOTAS}
    out: dict[str, int] = {}
    for name, value in raw.items():
        if name not in known:
            raise InvalidInput("Unknown quota", code=ec.QTA_UNKNOWN, quota=str(name)[:64])
        if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= MAX_LIMIT:
            raise InvalidInput(
                f"Limit must be an integer between 0 and {MAX_LIMIT}",
                code=ec.QTA_UNKNOWN,
                quota=name,
            )
        out[name] = value
    return out
