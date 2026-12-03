"""Team area: permission categories, the command -> permission map and ``/help``.

Pure logic (no discord import). Roles, personal permissions, hierarchy and anti-escalation
are decided by **gate**; the bot only offers what the acting account holds (a UI courtesy).
"""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass

from tower.intercom.gate_client import GateClient
from tower.intercom.handlers import Reply, card, guarded
from tower.intercom.i18n import t
from tower.intercom.ui import emojis

__all__ = [
    "ALL_PERMISSIONS",
    "CATEGORIES",
    "COMMAND_AREAS",
    "COMMAND_PERMISSIONS",
    "Category",
    "category",
    "command_allowed",
    "editable_permissions",
    "help_card",
    "new_permissions",
]


@dataclass(frozen=True, slots=True)
class Category:
    id: str
    icon: str
    permissions: tuple[str, ...]


CATEGORIES: tuple[Category, ...] = (
    Category(
        "cases",
        emojis.FOLDER,
        (
            "cases:read_public",
            "cases:read",
            "cases:create",
            "cases:contribute",
            "cases:review",
            "cases:respond",
            "cases:decide",
            "cases:publish",
            "queue:manage",
        ),
    ),
    Category(
        "factcheck",
        "",
        (
            "factcheck:ai_request",
            "claim_groups:manage",
            "reference_facts:write",
            "reference_facts:validate",
        ),
    ),
    Category(
        "discussions",
        emojis.MESSAGE,
        ("discussions:read", "discussions:post", "discussions:moderate"),
    ),
    Category("watchlist", emojis.EYE, ("watchlist:read", "watchlist:write")),
    Category("registry", emojis.BOOK, ("registry:read", "registry:write")),
    Category(
        "badges",
        emojis.VERIFIED,
        ("badges:read_public", "badges:submit", "badges:read", "badges:manage"),
    ),
    Category(
        "supervision",
        emojis.MONITOR_HEART,
        (
            "usage:read",
            "errors:read",
            "errors:manage",
            "quotas:manage",
            "audit:read",
            "ops:execute",
        ),
    ),
    Category(
        "users",
        emojis.GROUPS,
        (
            "users:read",
            "users:restrict",
            "users:manage",
            "users:ban",
            "roles:manage",
            "permissions:manage_others",
            "permissions:manage_self",
            "hierarchy:bypass",
        ),
    ),
)
"""Every grantable permission, grouped for the role and member panels (one select each)."""

ALL_PERMISSIONS: frozenset[str] = frozenset(p for c in CATEGORIES for p in c.permissions)

# --- Command -> required permission (``None``: any team member) ---------------------
_COMMANDS: tuple[tuple[str, str, str | None], ...] = (
    ("cases", "case show", "cases:read"),
    ("cases", "case take", "cases:review"),
    ("cases", "case validate", "cases:decide"),
    ("cases", "case reject", "cases:decide"),
    ("cases", "case publish", "cases:publish"),
    ("factcheck", "factcheck", "factcheck:ai_request"),
    ("factcheck", "factchecks", "cases:read"),
    ("factcheck", "group show", "cases:read"),
    ("factcheck", "group merge", "claim_groups:manage"),
    ("factcheck", "group split", "claim_groups:manage"),
    ("factcheck", "fact show", None),
    ("factcheck", "fact list", None),
    ("factcheck", "fact validate", "reference_facts:validate"),
    ("factcheck", "fact reject", "reference_facts:validate"),
    ("factcheck", "fact band", "reference_facts:validate"),
    ("watchlist", "watchlist list", "watchlist:read"),
    ("watchlist", "watchlist add", "watchlist:write"),
    ("watchlist", "watchlist edit", "watchlist:write"),
    ("watchlist", "watchlist deactivate", "watchlist:write"),
    ("registry", "registry show", "registry:read"),
    ("registry", "registry history", "registry:read"),
    ("registry", "registry set-tier", "registry:write"),
    ("registry", "registry set-control", "registry:write"),
    ("badges", "badge show", "badges:read"),
    ("badges", "badge history", "badges:read"),
    ("badges", "badge queue", "badges:read"),
    ("badges", "badge request", "badges:read"),
    ("badges", "badge report", "badges:read"),
    ("badges", "badge affiliation", "badges:read"),
    ("badges", "badge grant", "badges:manage"),
    ("badges", "badge revoke", "badges:manage"),
    ("badges", "badge block", "badges:manage"),
    ("badges", "badge unblock", "badges:manage"),
    ("badges", "badge affiliate", "badges:manage"),
    ("badges", "badge org-keys", "badges:read"),
    ("badges", "badge import", "badges:read"),
    ("supervision", "incidents list", "errors:read"),
    ("supervision", "incidents show", "errors:read"),
    ("supervision", "incidents resolve", "errors:manage"),
    ("supervision", "usage", "usage:read"),
    ("team", "roles", "roles:manage"),
    ("team", "member", "users:read"),
    ("team", "audit", "audit:read"),
    ("team", "help", None),
)
COMMAND_PERMISSIONS: dict[str, str | None] = {c: p for _, c, p in _COMMANDS}
"""Static map used by ``/help``; a command missing from it is shown to everyone."""
COMMAND_AREAS: tuple[tuple[str, tuple[str, ...]], ...] = tuple(
    (area, tuple(c for a, c, _ in _COMMANDS if a == area))
    for area in dict.fromkeys(a for a, _, _ in _COMMANDS)
)


def command_allowed(command: str, permissions: Collection[str]) -> bool:
    """Whether ``/help`` lists ``command`` for a member holding ``permissions``."""
    required = COMMAND_PERMISSIONS.get(command)
    return required is None or required in permissions


# --- Pure rules -------------------------------------------------------------------
def editable_permissions(
    actor_permissions: Collection[str], actor_is_owner: bool, category: Category
) -> tuple[str, ...]:
    """Permissions of ``category`` the actor may grant, deny or remove: all for an owner,
    else only those held (anti-escalation, also enforced by gate)."""
    if actor_is_owner:
        return category.permissions
    return tuple(p for p in category.permissions if p in actor_permissions)


def new_permissions(
    current: Collection[str], options: Collection[str], selected: Collection[str]
) -> frozenset[str]:
    """``(current - options) | (selected & options)``: a submitted select only decides
    the permissions it offered; a forged value outside ``options`` is ignored."""
    return (frozenset(current) - frozenset(options)) | (frozenset(selected) & frozenset(options))


def category(category_id: str) -> Category | None:
    return next((c for c in CATEGORIES if c.id == category_id), None)


# --- Help ---------------------------------------------------------------------------
@guarded
async def help_card(gate: GateClient, acting: int, locale: str) -> Reply:
    """Commands grouped by area, only those the member can use."""
    me = await gate.me(acting)
    permissions: Collection[str] = me.get("actor_permissions", ())
    sections: list[str] = []
    for area, commands in COMMAND_AREAS:
        lines = [
            t(
                locale,
                "help.line",
                command=command,
                description=t(locale, f"help.cmd.{command}"),
            )
            for command in commands
            if command_allowed(command, permissions)
        ]
        if lines:
            sections.append(f"**{t(locale, f'help.area.{area}')}**\n" + "\n".join(lines))
    if not sections:
        return card(t(locale, "help.title"), t(locale, "help.empty"), icon=emojis.COMMANDS)
    return card(t(locale, "help.title"), icon=emojis.COMMANDS, items=tuple(sections))
