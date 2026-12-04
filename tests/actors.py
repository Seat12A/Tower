"""Actors of people for use-case tests (the default roles, as presets)."""

from __future__ import annotations

from tower.core.domain.security import (
    BASE_ROLE_PERMISSIONS,
    EDITOR_PERMISSIONS,
    REVIEWER_PERMISSIONS,
    Actor,
    Permission,
)

PRESETS = {
    "reviewer": BASE_ROLE_PERMISSIONS | REVIEWER_PERMISSIONS,
    "editor": BASE_ROLE_PERMISSIONS | EDITOR_PERMISSIONS,
}


def person(
    discord_id: int,
    *roles: str,
    via: Actor | None = None,
    extra: frozenset[Permission] = frozenset(),
    is_owner: bool = False,
) -> Actor:
    """An account (id = ``discord_id``) holding the base role plus ``roles``."""
    held = set(BASE_ROLE_PERMISSIONS | extra)
    for role in roles:
        held |= PRESETS[role]
    rank = 2 if "editor" in roles else 1 if roles else 0
    # Without a service, the person acts in a website secure session (critical
    # permissions usable); through a service they stay dormant.
    return Actor.account(
        discord_id,
        frozenset(held),
        via,
        discord_id=discord_id,
        is_owner=is_owner,
        rank=rank,
        channel="web",
        secure_factor=None if via is not None else "webauthn",
    )
