"""Fixed processing profile built from the settings (version 0). The ``processing_profiles``
table is no longer read: profiles and their activation were removed."""

from __future__ import annotations

import json

from tower.core.config import Settings
from tower.core.domain.factcheck.profiles import LEVELS, LevelSettings, Profile

__all__ = ["default_profile"]


def default_profile(settings: Settings) -> Profile:
    thresholds: dict[str, float] = json.loads(settings.fc_e1_thresholds or "{}")
    budgets: dict[str, float] = json.loads(settings.fc_level_budgets_usd or "{}")
    caps = {
        "N0": 0.0,
        "N1": 0.0,
        "N2": settings.fc_cap_standard_usd,
        "N3": settings.fc_cap_standard_usd,
        "N4": settings.fc_cap_n4_usd,
    }
    levels = {}
    for name in LEVELS:
        budget = float(budgets.get(name, 0.0))
        levels[name] = LevelSettings(
            e1_threshold=1.0 if name == "N0" else float(thresholds.get(name, 0.0)),
            direct_reuse=name != "N4",
            unit_cap_usd=min(caps[name], budget),
            monthly_budget_usd=budget,
        )
    return Profile(
        version=0,
        levels=levels,
        match_same_threshold=settings.fc_match_same_threshold,
        match_grey_threshold=settings.fc_match_grey_threshold,
        draft_daily_quota=settings.fc_draft_daily_quota,
        e1_sample_rate=settings.fc_e1_sample_rate,
    )
