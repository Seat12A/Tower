"""Accounts, roles, personal permissions and the action log (redesign session 2).

Expand only: ``staff_members`` is left in place (no longer read by the new code) and
dropped in a later deployment. The default roles are seeded here (snapshot of
``tower.core.domain.security.DEFAULT_ROLES`` at the time of writing).

``audit_log`` is partitioned by month (``RANGE (created_at)``) with a default partition;
``audit_log_create_partition(date)`` creates one month and is called by the hangar
maintenance loop ahead of time. A trigger rejects UPDATE and DELETE: entries are
insert-only, and retention drops whole partitions.

Revision : 0021
Parents : 0020
Created : 2026-12-03
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0021"
down_revision: str | None = "0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ROLES = (
    (
        "Contributors",
        "base",
        0,
        False,
        [
            "badges:read_public",
            "badges:submit",
            "cases:contribute",
            "cases:create",
            "cases:read_public",
            "discussions:post",
            "discussions:read",
            "registry:read",
        ],
    ),
    (
        "Visitors",
        "visitors",
        0,
        False,
        [
            "badges:read_public",
            "badges:submit",
            "cases:read_public",
            "discussions:read",
            "registry:read",
        ],
    ),
    (
        "Reviewers",
        "custom",
        1,
        True,
        [
            "badges:read",
            "cases:read",
            "cases:respond",
            "cases:review",
            "reference_facts:write",
            "watchlist:read",
        ],
    ),
    (
        "Editors",
        "custom",
        2,
        True,
        [
            "badges:manage",
            "badges:read",
            "cases:decide",
            "cases:publish",
            "cases:read",
            "cases:respond",
            "cases:review",
            "claim_groups:manage",
            "discussions:moderate",
            "factcheck:ai_request",
            "queue:manage",
            "reference_facts:validate",
            "reference_facts:write",
            "registry:write",
            "usage:read",
            "users:read",
            "users:restrict",
            "watchlist:read",
            "watchlist:write",
        ],
    ),
)

_PARTITION_FUNCTION = """
CREATE FUNCTION audit_log_create_partition(month date) RETURNS text
LANGUAGE plpgsql AS $$
DECLARE
    start date := date_trunc('month', month)::date;
    name text := format('audit_log_y%sm%s', to_char(start, 'YYYY'), to_char(start, 'MM'));
BEGIN
    EXECUTE format(
        'CREATE TABLE IF NOT EXISTS %I PARTITION OF audit_log FOR VALUES FROM (%L) TO (%L)',
        name, start, (start + interval '1 month')::date
    );
    RETURN name;
END $$;
"""

_IMMUTABLE_FUNCTION = """
CREATE FUNCTION audit_log_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'audit_log is insert-only (% refused)', TG_OP;
END $$;
"""


def upgrade() -> None:
    op.create_table(
        "accounts",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("display_name", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), server_default=sa.text("'active'"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('active', 'restricted', 'banned')", name=op.f("ck_accounts_status")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_accounts")),
    )
    op.create_table(
        "account_links",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("account_id", sa.BigInteger(), nullable=False),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("external_id", sa.BigInteger(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("provider IN ('discord', 'x')", name=op.f("ck_account_links_provider")),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["accounts.id"],
            name=op.f("fk_account_links_account_id_accounts"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_account_links")),
        sa.UniqueConstraint("account_id", "provider", name="uq_account_links_account_provider"),
        sa.UniqueConstraint("provider", "external_id", name="uq_account_links_external"),
    )
    op.create_table(
        "roles",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("kind", sa.Text(), server_default=sa.text("'custom'"), nullable=False),
        sa.Column("position", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "permissions",
            postgresql.ARRAY(sa.Text()),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column("public", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("kind IN ('base', 'visitors', 'custom')", name=op.f("ck_roles_kind")),
        sa.CheckConstraint("position >= 0", name=op.f("ck_roles_position_non_negative")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_roles")),
    )
    op.create_index("uq_roles_name", "roles", [sa.text("lower(name)")], unique=True)
    op.create_index(
        "uq_roles_special_kind",
        "roles",
        ["kind"],
        unique=True,
        postgresql_where=sa.text("kind <> 'custom'"),
    )
    op.create_table(
        "account_roles",
        sa.Column("account_id", sa.BigInteger(), nullable=False),
        sa.Column("role_id", sa.BigInteger(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["accounts.id"],
            name=op.f("fk_account_roles_account_id_accounts"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["role_id"],
            ["roles.id"],
            name=op.f("fk_account_roles_role_id_roles"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("account_id", "role_id", name=op.f("pk_account_roles")),
    )
    op.create_index(op.f("ix_account_roles_role_id"), "account_roles", ["role_id"], unique=False)
    op.create_table(
        "account_permissions",
        sa.Column("account_id", sa.BigInteger(), nullable=False),
        sa.Column("permission", sa.Text(), nullable=False),
        sa.Column("state", sa.Text(), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("state IN ('allow', 'deny')", name=op.f("ck_account_permissions_state")),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["accounts.id"],
            name=op.f("fk_account_permissions_account_id_accounts"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("account_id", "permission", name=op.f("pk_account_permissions")),
    )
    op.execute("CREATE SEQUENCE audit_log_id_seq")
    op.create_table(
        "audit_log",
        sa.Column(
            "id",
            sa.BigInteger(),
            server_default=sa.text("nextval('audit_log_id_seq'::regclass)"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("actor", sa.Text(), nullable=False),
        sa.Column("account_id", sa.BigInteger(), nullable=True),
        sa.Column("channel", sa.Text(), nullable=True),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("outcome", sa.Text(), server_default=sa.text("'done'"), nullable=False),
        sa.Column("target_type", sa.Text(), nullable=True),
        sa.Column("target_id", sa.Text(), nullable=True),
        sa.Column(
            "data",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("request_id", sa.Text(), nullable=True),
        sa.Column("critical", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("prev_hash", sa.LargeBinary(length=32), nullable=True),
        sa.Column("hash", sa.LargeBinary(length=32), nullable=True),
        sa.CheckConstraint("outcome IN ('done', 'denied')", name=op.f("ck_audit_log_outcome")),
        sa.PrimaryKeyConstraint("id", "created_at", name=op.f("pk_audit_log")),
        postgresql_partition_by="RANGE (created_at)",
    )
    op.execute("ALTER SEQUENCE audit_log_id_seq OWNED BY audit_log.id")
    op.create_index(
        "ix_audit_log_account_created", "audit_log", ["account_id", "created_at"], unique=False
    )
    op.create_index(
        "ix_audit_log_action_created", "audit_log", ["action", "created_at"], unique=False
    )
    op.create_index(
        "ix_audit_log_critical",
        "audit_log",
        ["id"],
        unique=False,
        postgresql_where=sa.text("critical"),
    )
    op.create_index("ix_audit_log_target", "audit_log", ["target_type", "target_id"], unique=False)
    op.execute("CREATE TABLE audit_log_default PARTITION OF audit_log DEFAULT")
    op.execute(_PARTITION_FUNCTION)
    op.execute("SELECT audit_log_create_partition(current_date)")
    op.execute("SELECT audit_log_create_partition((current_date + interval '1 month')::date)")
    op.execute(_IMMUTABLE_FUNCTION)
    op.execute(
        "CREATE TRIGGER audit_log_immutable BEFORE UPDATE OR DELETE ON audit_log "
        "FOR EACH ROW EXECUTE FUNCTION audit_log_immutable()"
    )

    roles = sa.table(
        "roles",
        sa.column("name", sa.Text()),
        sa.column("kind", sa.Text()),
        sa.column("position", sa.Integer()),
        sa.column("public", sa.Boolean()),
        sa.column("permissions", postgresql.ARRAY(sa.Text())),
    )
    op.bulk_insert(
        roles,
        [
            {"name": n, "kind": k, "position": p, "public": pub, "permissions": perms}
            for n, k, p, pub, perms in _ROLES
        ],
    )


def downgrade() -> None:
    op.drop_table("audit_log")  # partitions and trigger go with it
    op.execute("DROP FUNCTION IF EXISTS audit_log_immutable()")
    op.execute("DROP FUNCTION IF EXISTS audit_log_create_partition(date)")
    op.execute("DROP SEQUENCE IF EXISTS audit_log_id_seq")
    op.drop_table("account_permissions")
    op.drop_index(op.f("ix_account_roles_role_id"), table_name="account_roles")
    op.drop_table("account_roles")
    op.drop_index("uq_roles_special_kind", table_name="roles")
    op.drop_index("uq_roles_name", table_name="roles")
    op.drop_table("roles")
    op.drop_table("account_links")
    op.drop_table("accounts")
