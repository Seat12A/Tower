from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Identity,
    Index,
    Integer,
    LargeBinary,
    Sequence,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from tower.core.db.base import Base
from tower.core.domain.security import PermissionState, RoleKind
from tower.core.models._helpers import check_in


class AccountStatus(StrEnum):
    ACTIVE = "active"
    RESTRICTED = "restricted"  # write suspended (discussions, contributions)
    BANNED = "banned"


class LinkProvider(StrEnum):
    DISCORD = "discord"
    X = "x"


class AuditOutcome(StrEnum):
    DONE = "done"
    DENIED = "denied"


class ServiceClient(Base):
    """Machine client (intercom bot, scripts) authenticated by service token.

    Only the SHA-256 fingerprint of the token is stored; the token is shown only once.
    """

    __tablename__ = "service_clients"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    name: Mapped[str] = mapped_column(Text, unique=True)
    token_hash: Mapped[bytes] = mapped_column(LargeBinary(32), unique=True)
    scopes: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=text("'{}'"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    revoked_at: Mapped[datetime | None]


class StaffMember(Base):
    """Ranked team member, identified by their Discord ID.

    ``roles`` are legacy presets (CLI); ``permissions`` is the explicit individual list,
    the single source of truth once a member's permissions have been edited."""

    __tablename__ = "staff_members"

    discord_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    display_name: Mapped[str | None] = mapped_column(Text)
    roles: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=text("'{}'"))
    permissions: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=text("'{}'"))
    active: Mapped[bool] = mapped_column(server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Account(Base):
    """A person (one type for everyone: team and public). Owners are not stored: they
    are the accounts linked to a Discord ID listed in ``TOWER_ADMIN_DISCORD_IDS``."""

    __tablename__ = "accounts"
    __table_args__ = (check_in("status", AccountStatus, "status"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    display_name: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default=text("'active'"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())


class AccountLink(Base):
    """External identity linked to an account (one per provider)."""

    __tablename__ = "account_links"
    __table_args__ = (
        check_in("provider", LinkProvider, "provider"),
        UniqueConstraint("provider", "external_id", name="uq_account_links_external"),
        UniqueConstraint("account_id", "provider", name="uq_account_links_account_provider"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"))
    provider: Mapped[str] = mapped_column(Text)
    external_id: Mapped[int] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Role(Base):
    """Ordered role, like a Discord role. ``position``: higher ranks higher; the base
    and Visitors roles (one each) sit at 0 and are never assigned explicitly."""

    __tablename__ = "roles"
    __table_args__ = (
        check_in("kind", RoleKind, "kind"),
        CheckConstraint("position >= 0", name="position_non_negative"),
        Index("uq_roles_name", text("lower(name)"), unique=True),
        Index(
            "uq_roles_special_kind",
            "kind",
            unique=True,
            postgresql_where=text("kind <> 'custom'"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(Text, server_default=text("'custom'"))
    position: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    permissions: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=text("'{}'"))
    public: Mapped[bool] = mapped_column(server_default=text("false"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())


class AccountRole(Base):
    __tablename__ = "account_roles"

    account_id: Mapped[int] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True
    )
    role_id: Mapped[int] = mapped_column(
        ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class AccountPermission(Base):
    """Personal permission override: ``allow`` or ``deny`` (no row = inherited)."""

    __tablename__ = "account_permissions"
    __table_args__ = (check_in("state", PermissionState, "state"),)

    account_id: Mapped[int] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True
    )
    permission: Mapped[str] = mapped_column(Text, primary_key=True)
    state: Mapped[str] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())


AUDIT_ID_SEQ = Sequence("audit_log_id_seq")
"""A sequence, not an identity: identity columns on partitioned tables need PG 17."""


class AuditEntry(Base):
    """Action log: every write (person, service or system), denied attempts included.

    Partitioned by month on ``created_at``; insert-only (a trigger rejects UPDATE and
    DELETE; retention drops whole partitions). Critical entries are hash-chained."""

    __tablename__ = "audit_log"
    __table_args__ = (
        check_in("outcome", AuditOutcome, "outcome"),
        Index("ix_audit_log_account_created", "account_id", "created_at"),
        Index("ix_audit_log_action_created", "action", "created_at"),
        Index("ix_audit_log_target", "target_type", "target_id"),
        Index("ix_audit_log_critical", "id", postgresql_where=text("critical")),
        {"postgresql_partition_by": "RANGE (created_at)"},
    )

    id: Mapped[int] = mapped_column(BigInteger, AUDIT_ID_SEQ, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(primary_key=True, server_default=func.now())
    actor: Mapped[str] = mapped_column(Text)
    """Actor label (``account:12@intercom``, ``service:radar``, ``system:hangar``)."""
    account_id: Mapped[int | None] = mapped_column(BigInteger)
    channel: Mapped[str | None] = mapped_column(Text)
    action: Mapped[str] = mapped_column(Text)
    outcome: Mapped[str] = mapped_column(Text, server_default=text("'done'"))
    target_type: Mapped[str | None] = mapped_column(Text)
    target_id: Mapped[str | None] = mapped_column(Text)
    data: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'"))
    reason: Mapped[str | None] = mapped_column(Text)
    request_id: Mapped[str | None] = mapped_column(Text)
    critical: Mapped[bool] = mapped_column(server_default=text("false"))
    prev_hash: Mapped[bytes | None] = mapped_column(LargeBinary(32))
    hash: Mapped[bytes | None] = mapped_column(LargeBinary(32))
