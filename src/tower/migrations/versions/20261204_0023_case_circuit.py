"""New case circuit (redesign session 4).

Expand only: new statuses next to the old ones (wider ``CHECK``), queue criteria and
investigator on ``cases``, ``case_events.kind``, and the instruction tables (framing,
evidence, note proposals, verdict versions, reviews, requests). Existing cases are
moved to the new statuses (received -> requested, in_review -> investigating,
validated -> published, rejected -> closed); the code still reads the old values. The
contract step (narrower ``CHECK``) comes with session 5.

Revision : 0023
Parents : 0022
Created : 2026-12-04
"""

from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0023"
down_revision: str | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ALL = (
    "'requested', 'investigating', 'reviewing', 'published', 'closed', "
    "'received', 'in_review', 'validated', 'rejected'"
)
_OLD = "'received', 'in_review', 'validated', 'published', 'rejected'"
_MOVES = (
    ("received", "requested"),
    ("in_review", "investigating"),
    ("validated", "published"),
    ("rejected", "closed"),
)
_EVENT_KINDS = (
    "'transition', 'framing', 'evidence', 'note', 'verdict', 'review', 'correction', "
    "'queue', 'request', 'ai_request'"
)
_UUID = sa.text("gen_random_uuid()")
_FALSE = sa.text("false")
_TRUE = sa.text("true")
_NOW = sa.text("now()")
_EMPTY_ARRAY = sa.text("'{}'::text[]")
_EMPTY_JSON = sa.text("'{}'::jsonb")


def _ts(name: str, *, nullable: bool = True, now: bool = False) -> sa.Column[Any]:
    return sa.Column(
        name,
        sa.TIMESTAMP(timezone=True),
        server_default=_NOW if now else None,
        nullable=nullable,
    )


def _account_fk(name: str) -> sa.Column[Any]:
    return sa.Column(name, sa.BigInteger(), nullable=True)


def upgrade() -> None:
    # --- cases ---------------------------------------------------------------------------
    op.drop_constraint(op.f("ck_cases_status"), "cases", type_="check")
    op.create_check_constraint(op.f("ck_cases_status"), "cases", f"status IN ({_ALL})")
    op.add_column(
        "cases", sa.Column("request_count", sa.Integer(), server_default="1", nullable=False)
    )
    op.add_column("cases", sa.Column("reach", sa.BigInteger(), nullable=True))
    op.add_column("cases", sa.Column("risk", sa.Text(), server_default="none", nullable=False))
    op.add_column("cases", sa.Column("investigator_id", sa.BigInteger(), nullable=True))
    op.create_check_constraint(
        op.f("ck_cases_risk"),
        "cases",
        "risk IN ('none', 'health', 'safety', 'elections', 'disaster')",
    )
    op.create_check_constraint(op.f("ck_cases_request_count"), "cases", "request_count >= 0")
    op.create_check_constraint(op.f("ck_cases_reach"), "cases", "reach IS NULL OR reach >= 0")
    op.create_foreign_key(
        op.f("fk_cases_investigator_id_accounts"),
        "cases",
        "accounts",
        ["investigator_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(op.f("ix_cases_investigator_id"), "cases", ["investigator_id"], unique=False)
    for old, new in _MOVES:
        op.execute(
            sa.text("UPDATE cases SET status = :new WHERE status = :old").bindparams(
                new=new, old=old
            )
        )

    # cases:read joins the base role (proposed verdicts are now masked).
    op.execute(
        "UPDATE roles SET permissions = array_append(permissions, 'cases:read') "
        "WHERE kind = 'base' AND NOT ('cases:read' = ANY(permissions))"
    )

    # --- case_events.kind ----------------------------------------------------------------
    op.add_column(
        "case_events",
        sa.Column("kind", sa.Text(), server_default="transition", nullable=False),
    )
    op.create_check_constraint(
        op.f("ck_case_events_kind"), "case_events", f"kind IN ({_EVENT_KINDS})"
    )

    # --- instruction tables --------------------------------------------------------------
    op.create_table(
        "case_requests",
        sa.Column("case_id", sa.BigInteger(), nullable=False),
        sa.Column("requester", sa.Text(), nullable=False),
        _ts("created_at", nullable=False, now=True),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["cases.id"],
            name=op.f("fk_case_requests_case_id_cases"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("case_id", "requester", name=op.f("pk_case_requests")),
    )
    op.create_table(
        "case_instructions",
        sa.Column("case_id", sa.BigInteger(), nullable=False),
        sa.Column("neutral_claim", sa.Text(), nullable=False),
        sa.Column("true_if", sa.Text(), nullable=False),
        sa.Column("false_if", sa.Text(), nullable=False),
        sa.Column("intuition", sa.Text(), nullable=False),
        sa.Column(
            "hypotheses", postgresql.ARRAY(sa.Text()), server_default=_EMPTY_ARRAY, nullable=False
        ),
        sa.Column("framed_by", sa.Text(), nullable=False),
        _ts("research_started_at"),
        sa.Column("revisions", sa.Integer(), server_default="0", nullable=False),
        _ts("created_at", nullable=False, now=True),
        _ts("updated_at", nullable=False, now=True),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["cases.id"],
            name=op.f("fk_case_instructions_case_id_cases"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("case_id", name=op.f("pk_case_instructions")),
    )
    op.create_table(
        "case_evidence",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("public_id", sa.UUID(), server_default=_UUID, nullable=False),
        sa.Column("case_id", sa.BigInteger(), nullable=False),
        sa.Column("side", sa.Text(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("url", sa.Text(), nullable=True),
        sa.Column("quote", sa.Text(), nullable=True),
        sa.Column("source_rank", sa.Text(), nullable=False),
        sa.Column("origin", sa.Text(), server_default="", nullable=False),
        sa.Column("competent", sa.Boolean(), server_default=_TRUE, nullable=False),
        sa.Column("stakeholder", sa.Boolean(), server_default=_FALSE, nullable=False),
        sa.Column("discriminating", sa.Boolean(), server_default=_TRUE, nullable=False),
        sa.Column("source_date", sa.Date(), nullable=True),
        sa.Column("ai_assisted", sa.Boolean(), server_default=_FALSE, nullable=False),
        sa.Column("conflict_of_interest", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("contributed_by", sa.Text(), nullable=False),
        _account_fk("contributor_account_id"),
        sa.Column("decided_by", sa.Text(), nullable=True),
        sa.Column("decision_reason", sa.Text(), nullable=True),
        _ts("decided_at"),
        _ts("created_at", nullable=False, now=True),
        sa.CheckConstraint("side IN ('refutes', 'supports')", name=op.f("ck_case_evidence_side")),
        sa.CheckConstraint(
            "source_rank IN ('primary', 'official', 'press', 'other')",
            name=op.f("ck_case_evidence_source_rank"),
        ),
        sa.CheckConstraint(
            "status IN ('proposed', 'accepted', 'rejected')", name=op.f("ck_case_evidence_status")
        ),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["cases.id"],
            name=op.f("fk_case_evidence_case_id_cases"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["contributor_account_id"],
            ["accounts.id"],
            name=op.f("fk_case_evidence_contributor_account_id_accounts"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_case_evidence")),
        sa.UniqueConstraint("public_id", name=op.f("uq_case_evidence_public_id")),
    )
    op.create_index("ix_case_evidence_case", "case_evidence", ["case_id", "id"], unique=False)
    op.create_table(
        "case_note_proposals",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("public_id", sa.UUID(), server_default=_UUID, nullable=False),
        sa.Column("case_id", sa.BigInteger(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("lang", sa.Text(), nullable=False),
        sa.Column(
            "links", postgresql.ARRAY(sa.Text()), server_default=_EMPTY_ARRAY, nullable=False
        ),
        sa.Column("ai_assisted", sa.Boolean(), server_default=_FALSE, nullable=False),
        sa.Column("conflict_of_interest", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("contributed_by", sa.Text(), nullable=False),
        _account_fk("contributor_account_id"),
        sa.Column("decided_by", sa.Text(), nullable=True),
        sa.Column("decision_reason", sa.Text(), nullable=True),
        _ts("decided_at"),
        _ts("created_at", nullable=False, now=True),
        sa.CheckConstraint(
            "status IN ('proposed', 'accepted', 'rejected')",
            name=op.f("ck_case_note_proposals_status"),
        ),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["cases.id"],
            name=op.f("fk_case_note_proposals_case_id_cases"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["contributor_account_id"],
            ["accounts.id"],
            name=op.f("fk_case_note_proposals_contributor_account_id_accounts"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_case_note_proposals")),
        sa.UniqueConstraint("public_id", name=op.f("uq_case_note_proposals_public_id")),
    )
    op.create_index(
        "ix_case_note_proposals_case", "case_note_proposals", ["case_id", "id"], unique=False
    )
    op.create_table(
        "case_verdicts",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("public_id", sa.UUID(), server_default=_UUID, nullable=False),
        sa.Column("case_id", sa.BigInteger(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("veracity", sa.Text(), nullable=False),
        sa.Column("context_need", sa.Text(), nullable=False),
        sa.Column(
            "context_types",
            postgresql.ARRAY(sa.Text()),
            server_default=_EMPTY_ARRAY,
            nullable=False,
        ),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("note_lang", sa.Text(), nullable=False),
        sa.Column(
            "links", postgresql.ARRAY(sa.Text()), server_default=_EMPTY_ARRAY, nullable=False
        ),
        sa.Column("fact_sheet", sa.Text(), nullable=True),
        sa.Column("would_change", sa.Text(), nullable=False),
        sa.Column("certainty", sa.Text(), nullable=False),
        sa.Column(
            "orientation",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=_EMPTY_JSON,
            nullable=False,
        ),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("drafted_by", sa.Text(), nullable=False),
        _account_fk("drafter_account_id"),
        _ts("submitted_at"),
        sa.Column("validated_by", sa.Text(), nullable=True),
        _ts("published_at"),
        sa.Column("correction_of_id", sa.BigInteger(), nullable=True),
        sa.Column("correction_kind", sa.Text(), nullable=True),
        sa.Column("correction_reason", sa.Text(), nullable=True),
        sa.Column("verdict_id", sa.BigInteger(), nullable=True),
        _ts("created_at", nullable=False, now=True),
        _ts("updated_at", nullable=False, now=True),
        sa.CheckConstraint(
            "veracity IN ('true', 'misleading', 'false', 'unverifiable')",
            name=op.f("ck_case_verdicts_veracity"),
        ),
        sa.CheckConstraint(
            "context_need IN ('none', 'useful', 'necessary')",
            name=op.f("ck_case_verdicts_context_need"),
        ),
        sa.CheckConstraint(
            "certainty IN ('established', 'very_likely', 'likely', 'uncertain')",
            name=op.f("ck_case_verdicts_certainty"),
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'submitted', 'published', 'superseded')",
            name=op.f("ck_case_verdicts_status"),
        ),
        sa.CheckConstraint(
            "correction_kind IN ('clarification', 'substantive', 'verdict_change')",
            name=op.f("ck_case_verdicts_correction_kind"),
        ),
        sa.CheckConstraint(
            "(correction_of_id IS NULL) = (correction_kind IS NULL)",
            name=op.f("ck_case_verdicts_correction_pair"),
        ),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["cases.id"],
            name=op.f("fk_case_verdicts_case_id_cases"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["drafter_account_id"],
            ["accounts.id"],
            name=op.f("fk_case_verdicts_drafter_account_id_accounts"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["correction_of_id"],
            ["case_verdicts.id"],
            name=op.f("fk_case_verdicts_correction_of_id_case_verdicts"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["verdict_id"],
            ["verdicts.id"],
            name=op.f("fk_case_verdicts_verdict_id_verdicts"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_case_verdicts")),
        sa.UniqueConstraint("case_id", "version", name=op.f("uq_case_verdicts_case_id_version")),
        sa.UniqueConstraint("public_id", name=op.f("uq_case_verdicts_public_id")),
    )
    op.create_index(
        "uq_case_verdicts_open",
        "case_verdicts",
        ["case_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('draft', 'submitted')"),
    )
    op.create_index(
        "uq_case_verdicts_published",
        "case_verdicts",
        ["case_id"],
        unique=True,
        postgresql_where=sa.text("status = 'published'"),
    )
    op.create_table(
        "case_reviews",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("case_id", sa.BigInteger(), nullable=False),
        sa.Column("case_verdict_id", sa.BigInteger(), nullable=False),
        sa.Column("reviewer", sa.Text(), nullable=False),
        _account_fk("reviewer_account_id"),
        sa.Column("decision", sa.Text(), nullable=False),
        sa.Column("best_objection", sa.Text(), nullable=False),
        sa.Column("objection_answer", sa.Text(), nullable=True),
        sa.Column(
            "orientation",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=_EMPTY_JSON,
            nullable=False,
        ),
        sa.Column("premortem", sa.Text(), nullable=True),
        sa.Column("comment", sa.Text(), nullable=True),
        _ts("created_at", nullable=False, now=True),
        sa.CheckConstraint(
            "decision IN ('approve', 'request_changes')", name=op.f("ck_case_reviews_decision")
        ),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["cases.id"],
            name=op.f("fk_case_reviews_case_id_cases"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["case_verdict_id"],
            ["case_verdicts.id"],
            name=op.f("fk_case_reviews_case_verdict_id_case_verdicts"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["reviewer_account_id"],
            ["accounts.id"],
            name=op.f("fk_case_reviews_reviewer_account_id_accounts"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_case_reviews")),
    )
    op.create_index(op.f("ix_case_reviews_case_id"), "case_reviews", ["case_id"], unique=False)
    op.create_index("ix_case_reviews_verdict", "case_reviews", ["case_verdict_id"], unique=False)


def downgrade() -> None:
    op.execute(
        "UPDATE roles SET permissions = array_remove(permissions, 'cases:read') WHERE kind = 'base'"
    )
    op.drop_table("case_reviews")
    op.drop_table("case_verdicts")
    op.drop_table("case_note_proposals")
    op.drop_table("case_evidence")
    op.drop_table("case_instructions")
    op.drop_table("case_requests")
    op.drop_constraint(op.f("ck_case_events_kind"), "case_events", type_="check")
    op.drop_column("case_events", "kind")
    # Published cases stay published (the old graph has no way back to validated).
    for old, new in (*_MOVES[:2], _MOVES[3], ("in_review", "reviewing")):
        op.execute(
            sa.text("UPDATE cases SET status = :old WHERE status = :new").bindparams(
                new=new, old=old
            )
        )
    op.drop_index(op.f("ix_cases_investigator_id"), table_name="cases")
    op.drop_constraint(op.f("fk_cases_investigator_id_accounts"), "cases", type_="foreignkey")
    op.drop_constraint(op.f("ck_cases_reach"), "cases", type_="check")
    op.drop_constraint(op.f("ck_cases_request_count"), "cases", type_="check")
    op.drop_constraint(op.f("ck_cases_risk"), "cases", type_="check")
    op.drop_column("cases", "investigator_id")
    op.drop_column("cases", "risk")
    op.drop_column("cases", "reach")
    op.drop_column("cases", "request_count")
    op.drop_constraint(op.f("ck_cases_status"), "cases", type_="check")
    op.create_check_constraint(op.f("ck_cases_status"), "cases", f"status IN ({_OLD})")
