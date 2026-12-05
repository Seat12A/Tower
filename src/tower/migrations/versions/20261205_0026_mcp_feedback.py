"""MCP feedback: post links, orientation justifications, registry proposals.

Expand only: ``content_items.links`` (JSONB, default ``[]``),
``case_verdicts.orientation_notes`` (JSONB, default ``{}``) and the new table
``source_registry_proposals``. The deployed code ignores all three.

Revision : 0026
Parents : 0025
Created : 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0026"
down_revision: str | None = "0025"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "content_items",
        sa.Column(
            "links",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
    )
    op.add_column(
        "case_verdicts",
        sa.Column(
            "orientation_notes",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
    )
    op.create_table(
        "source_registry_proposals",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column(
            "public_id",
            sa.UUID(),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("domain", sa.Text(), nullable=False),
        sa.Column("publisher", sa.Text(), nullable=False),
        sa.Column("tier", sa.Text(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("country", sa.Text(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("evidence_url", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), server_default=sa.text("'proposed'"), nullable=False),
        sa.Column("ai_assisted", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("proposed_by", sa.Text(), nullable=False),
        sa.Column("proposer_account_id", sa.BigInteger(), nullable=True),
        sa.Column("decided_by", sa.Text(), nullable=True),
        sa.Column("decision_reason", sa.Text(), nullable=True),
        sa.Column("decided_at", postgresql.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("entry_id", sa.BigInteger(), nullable=True),
        sa.Column(
            "created_at",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "tier IN ('primary', 'secondary', 'tertiary', 'avoid')",
            name=op.f("ck_source_registry_proposals_tier"),
        ),
        sa.CheckConstraint(
            "kind IN ('institution', 'statistics', 'court', 'parliament', 'agency', 'press', 'encyclopedia', 'fact_checker', 'academic', 'platform', 'other')",
            name=op.f("ck_source_registry_proposals_kind"),
        ),
        sa.CheckConstraint(
            "status IN ('proposed', 'accepted', 'rejected')",
            name=op.f("ck_source_registry_proposals_status"),
        ),
        sa.ForeignKeyConstraint(
            ["proposer_account_id"],
            ["accounts.id"],
            name=op.f("fk_source_registry_proposals_proposer_account_id_accounts"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["entry_id"],
            ["source_registry.id"],
            name=op.f("fk_source_registry_proposals_entry_id_source_registry"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_source_registry_proposals")),
        sa.UniqueConstraint("public_id", name=op.f("uq_source_registry_proposals_public_id")),
    )
    op.create_index(
        op.f("ix_source_registry_proposals_domain"),
        "source_registry_proposals",
        ["domain"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_source_registry_proposals_domain"), table_name="source_registry_proposals"
    )
    op.drop_table("source_registry_proposals")
    op.drop_column("case_verdicts", "orientation_notes")
    op.drop_column("content_items", "links")
