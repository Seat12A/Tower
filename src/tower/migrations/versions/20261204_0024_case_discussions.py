"""Case discussions (redesign session 5).

Expand: ``case_discussions`` (thread settings), ``discussion_messages`` (typed messages,
team response, moderation), ``discussion_reports``, ``accounts.restricted_until``
(temporary write suspension).
Contract of session 4: ``ck_cases_status`` narrowed to the five current statuses (any
legacy value left is rewritten first; the deployed code never writes them).

Revision : 0024
Parents : 0023
Created : 2026-12-04
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0024"
down_revision: str | None = "0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


_CURRENT = "'requested', 'investigating', 'reviewing', 'published', 'closed'"
_ALL = _CURRENT + ", 'received', 'in_review', 'validated', 'rejected'"


def upgrade() -> None:
    op.create_table(
        "case_discussions",
        sa.Column("case_id", sa.BigInteger(), nullable=False),
        sa.Column("slow_mode_s", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("closed_at", postgresql.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("closed_until", postgresql.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("updated_by", sa.Text(), nullable=False),
        sa.Column(
            "updated_at",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "slow_mode_s BETWEEN 0 AND 3600", name=op.f("ck_case_discussions_slow_mode")
        ),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["cases.id"],
            name=op.f("fk_case_discussions_case_id_cases"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("case_id", name=op.f("pk_case_discussions")),
    )
    op.create_table(
        "discussion_messages",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column(
            "public_id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False
        ),
        sa.Column("case_id", sa.BigInteger(), nullable=False),
        sa.Column("parent_id", sa.BigInteger(), nullable=True),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("lang", sa.Text(), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column("ai_assisted", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("author_account_id", sa.BigInteger(), nullable=True),
        sa.Column("author_label", sa.Text(), nullable=False),
        sa.Column("post_author", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("team", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("status", sa.Text(), server_default=sa.text("'visible'"), nullable=False),
        sa.Column("moderation_reason", sa.Text(), nullable=True),
        sa.Column("moderated_by", sa.Text(), nullable=True),
        sa.Column("moderated_at", postgresql.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("response", sa.Text(), nullable=True),
        sa.Column("response_text", sa.Text(), nullable=True),
        sa.Column("responded_by", sa.Text(), nullable=True),
        sa.Column("responded_at", postgresql.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("evidence_id", sa.BigInteger(), nullable=True),
        sa.Column(
            "created_at",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "kind IN ('question', 'refutes', 'supports', 'method_objection', 'correction_request', 'comment')",
            name=op.f("ck_discussion_messages_kind"),
        ),
        sa.CheckConstraint(
            "response IS NULL OR response IN ('pending', 'accepted', 'rejected')",
            name=op.f("ck_discussion_messages_response"),
        ),
        sa.CheckConstraint(
            "status IN ('visible', 'hidden')", name=op.f("ck_discussion_messages_status")
        ),
        sa.ForeignKeyConstraint(
            ["author_account_id"],
            ["accounts.id"],
            name=op.f("fk_discussion_messages_author_account_id_accounts"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["cases.id"],
            name=op.f("fk_discussion_messages_case_id_cases"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["evidence_id"],
            ["case_evidence.id"],
            name=op.f("fk_discussion_messages_evidence_id_case_evidence"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["parent_id"],
            ["discussion_messages.id"],
            name=op.f("fk_discussion_messages_parent_id_discussion_messages"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_discussion_messages")),
        sa.UniqueConstraint("public_id", name=op.f("uq_discussion_messages_public_id")),
    )
    op.create_index(
        "ix_discussion_messages_author",
        "discussion_messages",
        ["author_account_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_discussion_messages_case", "discussion_messages", ["case_id", "id"], unique=False
    )
    op.create_index(
        "ix_discussion_messages_pending",
        "discussion_messages",
        ["case_id"],
        unique=False,
        postgresql_where=sa.text("response = 'pending'"),
    )
    op.create_table(
        "discussion_reports",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column(
            "public_id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False
        ),
        sa.Column("message_id", sa.BigInteger(), nullable=False),
        sa.Column("reporter_account_id", sa.BigInteger(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), server_default=sa.text("'open'"), nullable=False),
        sa.Column("handled_by", sa.Text(), nullable=True),
        sa.Column("handled_at", postgresql.TIMESTAMP(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "reason IN ('attack', 'off_topic', 'spam', 'camp_call', 'other')",
            name=op.f("ck_discussion_reports_reason"),
        ),
        sa.CheckConstraint(
            "status IN ('open', 'upheld', 'dismissed')", name=op.f("ck_discussion_reports_status")
        ),
        sa.ForeignKeyConstraint(
            ["message_id"],
            ["discussion_messages.id"],
            name=op.f("fk_discussion_reports_message_id_discussion_messages"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["reporter_account_id"],
            ["accounts.id"],
            name=op.f("fk_discussion_reports_reporter_account_id_accounts"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_discussion_reports")),
        sa.UniqueConstraint(
            "message_id",
            "reporter_account_id",
            name=op.f("uq_discussion_reports_message_id_reporter_account_id"),
        ),
        sa.UniqueConstraint("public_id", name=op.f("uq_discussion_reports_public_id")),
    )
    op.create_index(
        "ix_discussion_reports_open",
        "discussion_reports",
        ["created_at"],
        unique=False,
        postgresql_where=sa.text("status = 'open'"),
    )
    op.add_column(
        "accounts",
        sa.Column("restricted_until", postgresql.TIMESTAMP(timezone=True), nullable=True),
    )
    op.execute(
        "UPDATE cases SET status = CASE status WHEN 'received' THEN 'requested' "
        "WHEN 'in_review' THEN 'investigating' WHEN 'validated' THEN 'published' "
        "WHEN 'rejected' THEN 'closed' END "
        "WHERE status IN ('received', 'in_review', 'validated', 'rejected')"
    )
    op.drop_constraint(op.f("ck_cases_status"), "cases", type_="check")
    op.create_check_constraint(op.f("ck_cases_status"), "cases", f"status IN ({_CURRENT})")


def downgrade() -> None:
    op.drop_constraint(op.f("ck_cases_status"), "cases", type_="check")
    op.create_check_constraint(op.f("ck_cases_status"), "cases", f"status IN ({_ALL})")
    op.drop_column("accounts", "restricted_until")
    op.drop_index(
        "ix_discussion_reports_open",
        table_name="discussion_reports",
        postgresql_where=sa.text("status = 'open'"),
    )
    op.drop_table("discussion_reports")
    op.drop_index(
        "ix_discussion_messages_pending",
        table_name="discussion_messages",
        postgresql_where=sa.text("response = 'pending'"),
    )
    op.drop_index("ix_discussion_messages_case", table_name="discussion_messages")
    op.drop_index("ix_discussion_messages_author", table_name="discussion_messages")
    op.drop_table("discussion_messages")
    op.drop_table("case_discussions")
