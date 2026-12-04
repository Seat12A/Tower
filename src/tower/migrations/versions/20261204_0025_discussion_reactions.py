"""Simpler case discussions: reactions and mentions (redesign, after session 6).

Expand: ``discussion_reactions``, ``discussion_messages.mention_account_ids`` and
``case_mentions``, a default for ``discussion_messages.kind`` (typed messages removed;
the new code no longer writes it). The deprecated columns and ``discussion_reports`` are
dropped by a later contract migration, once this code is deployed.

Revision : 0025
Parents : 0024
Created : 2026-12-04
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0025"
down_revision: str | None = "0024"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "discussion_reactions",
        sa.Column("message_id", sa.BigInteger(), nullable=False),
        sa.Column("account_id", sa.BigInteger(), nullable=False),
        sa.Column("emoji", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["accounts.id"],
            name=op.f("fk_discussion_reactions_account_id_accounts"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["message_id"],
            ["discussion_messages.id"],
            name=op.f("fk_discussion_reactions_message_id_discussion_messages"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "message_id", "account_id", "emoji", name=op.f("pk_discussion_reactions")
        ),
    )
    op.create_index(
        "ix_discussion_reactions_account", "discussion_reactions", ["account_id"], unique=False
    )
    op.add_column(
        "discussion_messages",
        sa.Column(
            "mention_account_ids",
            postgresql.ARRAY(sa.BigInteger()),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
    )
    op.add_column(
        "discussion_messages",
        sa.Column(
            "case_mentions",
            postgresql.ARRAY(sa.Text()),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
    )
    op.alter_column(
        "discussion_messages",
        "kind",
        existing_type=sa.TEXT(),
        server_default=sa.text("'comment'"),
        existing_nullable=False,
    )


def downgrade() -> None:
    op.alter_column(
        "discussion_messages",
        "kind",
        existing_type=sa.TEXT(),
        server_default=None,
        existing_nullable=False,
    )
    op.drop_column("discussion_messages", "case_mentions")
    op.drop_column("discussion_messages", "mention_account_ids")
    op.drop_index("ix_discussion_reactions_account", table_name="discussion_reactions")
    op.drop_table("discussion_reactions")
