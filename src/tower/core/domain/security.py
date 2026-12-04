"""Actors, roles and permissions.

An actor is resolved on each request (gate) or set by the process (system).
Permissions are checked in the use cases, not only in the API: a new client
(bot, script) therefore cannot bypass them.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from enum import StrEnum

from tower.core.domain import error_codes as ec
from tower.core.domain.errors import InvalidInput, PermissionDenied


class Permission(StrEnum):
    # Cases and fact-check
    CASE_READ_PUBLIC = "cases:read_public"
    CASE_READ = "cases:read"
    CASE_CREATE = "cases:create"
    CASE_CONTRIBUTE = "cases:contribute"
    CASE_REVIEW = "cases:review"
    CASE_RESPOND = "cases:respond"
    CASE_DECIDE = "cases:decide"
    CASE_PUBLISH = "cases:publish"
    QUEUE_MANAGE = "queue:manage"
    FACTCHECK_AI_REQUEST = "factcheck:ai_request"
    GROUPS_MANAGE = "claim_groups:manage"
    FACTS_WRITE = "reference_facts:write"
    FACTS_VALIDATE = "reference_facts:validate"
    # Discussions
    DISCUSSIONS_READ = "discussions:read"
    DISCUSSIONS_POST = "discussions:post"
    DISCUSSIONS_MODERATE = "discussions:moderate"
    # Accounts, roles and permissions
    USERS_READ = "users:read"
    USERS_RESTRICT = "users:restrict"
    USERS_MANAGE = "users:manage"
    USERS_BAN = "users:ban"
    ROLES_MANAGE = "roles:manage"
    PERMISSIONS_MANAGE_OTHERS = "permissions:manage_others"
    PERMISSIONS_MANAGE_SELF = "permissions:manage_self"
    HIERARCHY_BYPASS = "hierarchy:bypass"
    # Sources, watchlist, badges
    REGISTRY_READ = "registry:read"
    REGISTRY_WRITE = "registry:write"
    WATCHLIST_READ = "watchlist:read"
    WATCHLIST_WRITE = "watchlist:write"
    BADGES_READ_PUBLIC = "badges:read_public"
    BADGES_SUBMIT = "badges:submit"
    BADGES_READ = "badges:read"
    BADGES_MANAGE = "badges:manage"
    BADGES_ORG_MANAGE = "badges:org_manage"  # an organisation manages its affiliates
    # Operations
    USAGE_READ = "usage:read"
    QUOTAS_MANAGE = "quotas:manage"
    ERRORS_READ = "errors:read"
    ERRORS_MANAGE = "errors:manage"
    AUDIT_READ = "audit:read"
    OPS_EXECUTE = "ops:execute"
    CONTENT_INGEST = "content:ingest"
    EVENTS_READ = "events:read"


class ActorKind(StrEnum):
    SYSTEM = "system"  # internal processes (hangar, radar)
    SERVICE = "service"  # client authenticated by service token (bot…)
    ACCOUNT = "account"  # a person, acting via a service (Discord ID) for now
    INSTALLATION = "installation"  # Chromium extension (anonymous token)
    ORGANIZATION = "organization"  # badged organisation (organisation key)
    ANONYMOUS = "anonymous"  # not signed in (website)


class RoleKind(StrEnum):
    BASE = "base"  # every signed-in account holds it implicitly (like @everyone)
    VISITORS = "visitors"  # people who are not signed in
    CUSTOM = "custom"


class PermissionState(StrEnum):
    """Personal permission override; no row means "inherited" from the roles."""

    ALLOW = "allow"
    DENY = "deny"


NOT_GRANTABLE = frozenset(
    {Permission.CONTENT_INGEST, Permission.EVENTS_READ, Permission.BADGES_ORG_MANAGE}
)
"""Permissions of non-person actors (services, extension, organisations)."""
GRANTABLE_PERMISSIONS: frozenset[Permission] = frozenset(Permission) - NOT_GRANTABLE
"""Permissions a role or a person can hold."""

CRITICAL_PERMISSIONS = frozenset(
    {
        Permission.USERS_MANAGE,
        Permission.USERS_BAN,
        Permission.ROLES_MANAGE,
        Permission.PERMISSIONS_MANAGE_OTHERS,
        Permission.PERMISSIONS_MANAGE_SELF,
        Permission.HIERARCHY_BYPASS,
        Permission.QUOTAS_MANAGE,
        Permission.AUDIT_READ,
        Permission.OPS_EXECUTE,
    }
)
"""Usable only in a secure session opened on the website with a second factor; never
through a service (bot), an OAuth client (MCP) or a normal session. Their use is chained
in the audit log."""

RECONFIRM_PERMISSIONS = frozenset({Permission.USERS_BAN, Permission.OPS_EXECUTE})
"""Each use needs a fresh security-key signature bound to the action, even in a secure
session (account deletion too)."""

VISITOR_ALLOWED = frozenset(
    {
        Permission.CASE_READ_PUBLIC,
        Permission.CASE_READ,
        Permission.DISCUSSIONS_READ,
        Permission.REGISTRY_READ,
        Permission.BADGES_READ_PUBLIC,
        Permission.BADGES_SUBMIT,
    }
)
"""The only permissions the "Visitors" role may carry: reads, plus badge requests and
reports (already open to anonymous users). No write can be tied to a person without an
account."""

BASE_ROLE_PERMISSIONS = frozenset(
    {
        Permission.CASE_READ_PUBLIC,
        Permission.CASE_READ,
        Permission.CASE_CREATE,
        Permission.CASE_CONTRIBUTE,
        Permission.DISCUSSIONS_READ,
        Permission.DISCUSSIONS_POST,
        Permission.REGISTRY_READ,
        Permission.BADGES_READ_PUBLIC,
        Permission.BADGES_SUBMIT,
    }
)
REVIEWER_PERMISSIONS = frozenset(
    {
        Permission.CASE_READ,
        Permission.CASE_REVIEW,
        Permission.CASE_RESPOND,
        Permission.FACTS_WRITE,
        Permission.WATCHLIST_READ,
        Permission.BADGES_READ,
    }
)
EDITOR_PERMISSIONS = REVIEWER_PERMISSIONS | {
    Permission.CASE_DECIDE,
    Permission.CASE_PUBLISH,
    Permission.QUEUE_MANAGE,
    Permission.FACTCHECK_AI_REQUEST,
    Permission.GROUPS_MANAGE,
    Permission.FACTS_VALIDATE,
    Permission.DISCUSSIONS_MODERATE,
    Permission.USERS_READ,
    Permission.USERS_RESTRICT,
    Permission.REGISTRY_WRITE,
    Permission.WATCHLIST_WRITE,
    Permission.BADGES_MANAGE,
    Permission.USAGE_READ,
}
VISITORS_ROLE_PERMISSIONS = VISITOR_ALLOWED - {Permission.CASE_READ}
"""``cases:read`` is in the base role since redesign session 4 (proposed verdicts are
masked before validation). Anonymous visitors still see published cases only (public
responses are cached); the Visitors role may be given ``cases:read`` by hand."""


@dataclass(frozen=True, slots=True)
class DefaultRole:
    name: str
    kind: RoleKind
    position: int
    permissions: frozenset[Permission]
    public: bool = False


DEFAULT_ROLES: tuple[DefaultRole, ...] = (
    DefaultRole("Contributors", RoleKind.BASE, 0, BASE_ROLE_PERMISSIONS),
    DefaultRole("Visitors", RoleKind.VISITORS, 0, VISITORS_ROLE_PERMISSIONS),
    DefaultRole("Reviewers", RoleKind.CUSTOM, 1, REVIEWER_PERMISSIONS, public=True),
    DefaultRole("Editors", RoleKind.CUSTOM, 2, EDITOR_PERMISSIONS, public=True),
)
"""Roles created by the migration (and re-created by the tests); all editable."""

PUBLIC_PERMISSIONS = VISITORS_ROLE_PERMISSIONS
"""Fallback for anonymous users when the "Visitors" role cannot be read."""
INSTALLATION_PERMISSIONS = frozenset(
    {Permission.CONTENT_INGEST, Permission.BADGES_READ_PUBLIC, Permission.BADGES_SUBMIT}
)
ORGANIZATION_PERMISSIONS = frozenset(
    {
        Permission.CASE_READ_PUBLIC,
        Permission.BADGES_READ_PUBLIC,
        Permission.BADGES_SUBMIT,
        Permission.BADGES_ORG_MANAGE,
    }
)
SERVICE_BASE_PERMISSIONS = ORGANIZATION_PERMISSIONS - {Permission.BADGES_ORG_MANAGE}
"""Added to every service token's scopes (public reads)."""


_LEGACY_NAMES = {
    "staff:read": "users:read",
    "staff:manage": "roles:manage",
    "factcheck:request": "factcheck:ai_request",
}
_LEGACY_PREFIXES = (("dossiers:", "cases:"),)
"""Old permission names still accepted (stored service scopes, typed names). Removed
names (``profiles:*``, ``levels:override``) parse as unknown and are ignored."""


def to_permission(value: str) -> Permission | None:
    """Permission of a stored or typed name (legacy names included), else ``None``."""
    for old, new in _LEGACY_PREFIXES:
        if value.startswith(old):
            value = new + value[len(old) :]
    value = _LEGACY_NAMES.get(value, value)
    return Permission(value) if value in Permission else None


def parse_grantable(
    values: Iterable[str], *, allowed: frozenset[Permission] = GRANTABLE_PERMISSIONS
) -> frozenset[Permission]:
    """Validate permission names for a role or a person (``InvalidInput`` otherwise)."""
    out: set[Permission] = set()
    for value in values:
        permission = to_permission(str(value))
        if permission is None:
            raise InvalidInput(
                "Unknown permission", code=ec.STF_BAD_PERMISSION, permission=str(value)[:64]
            )
        if permission not in allowed:
            raise InvalidInput(
                "Permission cannot be granted here",
                code=ec.STF_BAD_PERMISSION,
                permission=permission.value,
            )
        out.add(permission)
    return frozenset(out)


def effective_permissions(
    role_permissions: Iterable[Iterable[str]],
    allowed: Iterable[str],
    denied: Iterable[str],
    *,
    is_owner: bool,
) -> frozenset[Permission]:
    """``(roles ∪ allow) − deny``; everything for an owner (no deny applies)."""
    if is_owner:
        return GRANTABLE_PERMISSIONS

    def parse(values: Iterable[str]) -> set[Permission]:
        return {q for v in values if (q := to_permission(v)) is not None}

    granted: set[Permission] = set()
    for permissions in role_permissions:
        granted |= parse(permissions)
    granted |= parse(allowed)
    return frozenset(granted - parse(denied)) & GRANTABLE_PERMISSIONS


def check_escalation(
    actor_holds: frozenset[Permission], touched: Iterable[Permission], *, is_owner: bool
) -> None:
    """Anti-escalation (``TWR-STF-006``): one only grants, denies or removes permissions
    one holds. Only owners are exempt; no permission bypasses this rule."""
    if is_owner:
        return
    forbidden = set(touched) - actor_holds
    if forbidden:
        raise PermissionDenied(
            "You can only grant, deny or remove permissions you hold yourself",
            code=ec.STF_ESCALATION,
            permissions=sorted(p.value for p in forbidden),
        )


OWNER_RANK = 1 << 30
"""Rank of an owner: above every role."""


def check_rank(actor_rank: int, target_rank: int, *, bypass: bool, target_is_owner: bool) -> None:
    """Hierarchy: act only on roles or people strictly below one's highest role.
    ``hierarchy:bypass`` lifts this, never towards an owner."""
    if target_is_owner and actor_rank < OWNER_RANK:
        raise PermissionDenied("Owners cannot be modified", code=ec.ACC_OWNER_PROTECTED)
    if target_rank >= actor_rank and not bypass:
        raise PermissionDenied(
            "Target ranks equal to or above your highest role",
            code=ec.ACC_HIERARCHY,
            actor_rank=actor_rank,
            target_rank=target_rank,
        )


RESTRICTED_WRITE = frozenset(
    {Permission.DISCUSSIONS_POST, Permission.CASE_CONTRIBUTE, Permission.CASE_CREATE}
)
"""Removed from a ``restricted`` account while the restriction lasts (writing
suspended: discussions, contributions, requests)."""


@dataclass(frozen=True, slots=True)
class Actor:
    kind: ActorKind
    id: str | None = None
    permissions: frozenset[Permission] = field(default_factory=frozenset)
    via: str | None = None
    """Service through which a person acts (e.g. ``intercom``)."""
    discord_id: int | None = None
    """Linked Discord ID of an account acting through the bot."""
    is_owner: bool = False
    rank: int = 0
    """Position of the account's highest role (``OWNER_RANK`` for an owner)."""
    dormant: frozenset[Permission] = field(default_factory=frozenset)
    """Critical permissions held but not usable here (no secure session, or a channel
    that never allows them)."""
    session_id: int | None = None
    """Server-side session (web, secure or OAuth) the actor was resolved from."""
    secure_factor: str | None = None
    """Second factor of the open secure session (``webauthn``, ``totp``, ``recovery``)."""
    channel: str | None = None
    """``web``, ``oauth`` (client id in ``via``), or None (service, CLI, job)."""

    @property
    def label(self) -> str:
        """Stable representation for audit logs (``account:12@intercom``)."""
        base = f"{self.kind.value}:{self.id}" if self.id else self.kind.value
        return f"{base}@{self.via}" if self.via else base

    @property
    def account_id(self) -> int | None:
        return int(self.id) if self.kind is ActorKind.ACCOUNT and self.id else None

    def can(self, permission: Permission) -> bool:
        return permission in self.permissions

    @property
    def secure(self) -> bool:
        return self.secure_factor is not None

    def require(self, permission: Permission) -> None:
        if permission in self.dormant:
            raise PermissionDenied(
                f"Permission {permission.value} needs a secure session",
                code=ec.AUTH_SECURE_SESSION_REQUIRED,
                permission=permission.value,
            )
        if permission not in self.permissions:
            raise PermissionDenied(
                f"Missing permission: {permission.value}", permission=permission.value
            )

    # --- Factories --------------------------------------------------------------
    @classmethod
    def system(cls, name: str) -> Actor:
        """Internal process or CLI operator: every permission, above every role."""
        return cls(ActorKind.SYSTEM, name, frozenset(Permission), is_owner=True, rank=OWNER_RANK)

    @classmethod
    def anonymous(cls, permissions: frozenset[Permission] = PUBLIC_PERMISSIONS) -> Actor:
        """Not signed in: the permissions of the "Visitors" role."""
        return cls(ActorKind.ANONYMOUS, None, permissions & VISITOR_ALLOWED)

    @classmethod
    def installation(cls) -> Actor:
        """Chromium extension. Anonymous: the token is never part of the actor."""
        return cls(ActorKind.INSTALLATION, None, INSTALLATION_PERMISSIONS)

    @classmethod
    def organization(cls, org_badge_public_id: str) -> Actor:
        """Badged organisation authenticated by its organisation key."""
        return cls(ActorKind.ORGANIZATION, org_badge_public_id, ORGANIZATION_PERMISSIONS)

    @classmethod
    def service(cls, name: str, scopes: frozenset[Permission]) -> Actor:
        return cls(ActorKind.SERVICE, name, scopes | SERVICE_BASE_PERMISSIONS)

    @classmethod
    def account(
        cls,
        account_id: int,
        permissions: frozenset[Permission],
        via: Actor | None = None,
        *,
        discord_id: int | None = None,
        is_owner: bool = False,
        rank: int = 0,
        session_id: int | None = None,
        secure_factor: str | None = None,
        channel: str | None = None,
        client_id: str | None = None,
    ) -> Actor:
        """A person. Through a service, rights = effective permissions ∩ the service's
        scopes (a bot token never widens what the person holds).

        Critical permissions stay dormant unless the person acts directly on the website
        (``channel="web"``) in a secure session (``secure_factor`` set): never through a
        service or an OAuth client, owners included."""
        held = GRANTABLE_PERMISSIONS if is_owner else permissions & GRANTABLE_PERMISSIONS
        if via is not None:
            held = held & via.permissions
        usable_critical = via is None and channel == "web" and secure_factor is not None
        dormant = frozenset() if usable_critical else held & CRITICAL_PERMISSIONS
        return cls(
            ActorKind.ACCOUNT,
            str(account_id),
            held - dormant,
            via=via.id if via is not None else client_id,
            discord_id=discord_id,
            is_owner=is_owner,
            rank=OWNER_RANK if is_owner else rank,
            dormant=dormant,
            session_id=session_id,
            secure_factor=secure_factor if usable_critical else None,
            channel=channel,
        )
