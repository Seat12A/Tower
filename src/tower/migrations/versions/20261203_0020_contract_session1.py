"""Contract of redesign session 1.

Drops the tables and columns no longer written or read (processing profiles, level
overrides, narratives, scheduler runs, router and confidence models, group priority
and level bookkeeping) and removes ``moderation`` from the ``cases.kind`` CHECK
(existing moderation rows become ``fact_check``).

Revision : 0020
Parents : 0019
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("UPDATE cases SET kind = 'fact_check' WHERE kind = 'moderation'")
    op.drop_constraint(op.f("ck_cases_kind"), "cases", type_="check")
    op.create_check_constraint(op.f("ck_cases_kind"), "cases", "kind IN ('fact_check')")
    op.drop_constraint(
        op.f("fk_content_extractions_narrative_id_narratives"),
        "content_extractions",
        type_="foreignkey",
    )
    op.drop_column("content_extractions", "narrative_id")
    op.drop_index(op.f("ix_scheduler_runs_started"), table_name="scheduler_runs")
    op.drop_table("scheduler_runs")
    op.drop_table("narrative_novelty")
    op.drop_index(op.f("ix_level_overrides_target"), table_name="level_overrides")
    op.drop_table("level_overrides")
    op.drop_index(op.f("ix_narrative_events_narrative"), table_name="narrative_events")
    op.drop_table("narrative_events")
    op.drop_index(
        op.f("uq_router_models_active"), table_name="router_models", postgresql_where="active"
    )
    op.drop_table("router_models")
    op.drop_index(
        op.f("uq_confidence_models_active"),
        table_name="confidence_models",
        postgresql_where="active",
    )
    op.drop_table("confidence_models")
    op.drop_index(op.f("ix_narrative_stats_window_end"), table_name="narrative_stats")
    op.drop_table("narrative_stats")
    op.drop_index(
        op.f("uq_narrative_groups_active_group"),
        table_name="narrative_groups",
        postgresql_where="(removed_at IS NULL)",
    )
    op.drop_table("narrative_groups")
    op.drop_index(
        op.f("uq_processing_profiles_active"),
        table_name="processing_profiles",
        postgresql_where="active",
    )
    op.drop_table("processing_profiles")
    op.drop_index(op.f("ix_narratives_state_activity"), table_name="narratives")
    op.drop_table("narratives")
    op.drop_column("claim_groups", "priority")
    op.drop_column("claim_groups", "level_changed_at")
    op.drop_column("claim_groups", "below_threshold_since")


def downgrade() -> None:
    op.drop_constraint(op.f("ck_cases_kind"), "cases", type_="check")
    op.create_check_constraint(
        op.f("ck_cases_kind"), "cases", "kind IN ('fact_check', 'moderation')"
    )
    op.add_column(
        "content_extractions",
        sa.Column("narrative_id", sa.BIGINT(), autoincrement=False, nullable=True),
    )
    op.add_column(
        "claim_groups",
        sa.Column(
            "below_threshold_since",
            postgresql.TIMESTAMP(timezone=True),
            autoincrement=False,
            nullable=True,
        ),
    )
    op.add_column(
        "claim_groups",
        sa.Column(
            "level_changed_at",
            postgresql.TIMESTAMP(timezone=True),
            autoincrement=False,
            nullable=True,
        ),
    )
    op.add_column(
        "claim_groups",
        sa.Column(
            "priority",
            sa.DOUBLE_PRECISION(precision=53),
            server_default=sa.text("0"),
            autoincrement=False,
            nullable=False,
        ),
    )
    op.create_table(
        "narratives",
        sa.Column(
            "id",
            sa.BIGINT(),
            sa.Identity(
                always=False,
                start=1,
                increment=1,
                minvalue=1,
                maxvalue=9223372036854775807,
                cycle=False,
                cache=1,
            ),
            autoincrement=True,
            nullable=False,
        ),
        sa.Column(
            "public_id",
            sa.UUID(),
            server_default=sa.text("gen_random_uuid()"),
            autoincrement=False,
            nullable=False,
        ),
        sa.Column("title", sa.TEXT(), autoincrement=False, nullable=True),
        sa.Column(
            "title_status",
            sa.TEXT(),
            server_default=sa.text("'none'::text"),
            autoincrement=False,
            nullable=False,
        ),
        sa.Column("state", sa.TEXT(), autoincrement=False, nullable=False),
        sa.Column("theme", sa.TEXT(), autoincrement=False, nullable=True),
        sa.Column("founder_group_id", sa.BIGINT(), autoincrement=False, nullable=False),
        sa.Column(
            "medoid_group_ids",
            postgresql.ARRAY(sa.BIGINT()),
            server_default=sa.text("'{}'::bigint[]"),
            autoincrement=False,
            nullable=False,
        ),
        sa.Column(
            "medoids_elected_at",
            postgresql.TIMESTAMP(timezone=True),
            autoincrement=False,
            nullable=True,
        ),
        sa.Column("previous_narrative_id", sa.BIGINT(), autoincrement=False, nullable=True),
        sa.Column("merged_into_id", sa.BIGINT(), autoincrement=False, nullable=True),
        sa.Column("representative_group_id", sa.BIGINT(), autoincrement=False, nullable=True),
        sa.Column(
            "split_suggested",
            sa.BOOLEAN(),
            server_default=sa.text("false"),
            autoincrement=False,
            nullable=False,
        ),
        sa.Column(
            "state_changed_at",
            postgresql.TIMESTAMP(timezone=True),
            autoincrement=False,
            nullable=True,
        ),
        sa.Column(
            "surge_started_at",
            postgresql.TIMESTAMP(timezone=True),
            autoincrement=False,
            nullable=True,
        ),
        sa.Column(
            "below_watch_since",
            postgresql.TIMESTAMP(timezone=True),
            autoincrement=False,
            nullable=True,
        ),
        sa.Column(
            "opened_at",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            autoincrement=False,
            nullable=False,
        ),
        sa.Column(
            "last_activity_at",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            autoincrement=False,
            nullable=False,
        ),
        sa.Column(
            "closed_at", postgresql.TIMESTAMP(timezone=True), autoincrement=False, nullable=True
        ),
        sa.Column(
            "created_at",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            autoincrement=False,
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            autoincrement=False,
            nullable=False,
        ),
        sa.CheckConstraint(
            "state = ANY (ARRAY['active'::text, 'watch'::text, 'surge'::text, 'alert'::text, 'closed'::text])",
            name=op.f("ck_narratives_state"),
        ),
        sa.CheckConstraint(
            "title_status = ANY (ARRAY['none'::text, 'draft'::text, 'validated'::text])",
            name=op.f("ck_narratives_title_status"),
        ),
        sa.CheckConstraint(
            "cardinality(medoid_group_ids) <= 3", name=op.f("ck_narratives_medoids_max")
        ),
        sa.ForeignKeyConstraint(
            ["founder_group_id"],
            ["claim_groups.id"],
            name=op.f("fk_narratives_founder_group_id_claim_groups"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["merged_into_id"],
            ["narratives.id"],
            name=op.f("fk_narratives_merged_into_id_narratives"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["previous_narrative_id"],
            ["narratives.id"],
            name=op.f("fk_narratives_previous_narrative_id_narratives"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["representative_group_id"],
            ["claim_groups.id"],
            name=op.f("fk_narratives_representative_group_id_claim_groups"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_narratives")),
        sa.UniqueConstraint(
            "public_id",
            name=op.f("uq_narratives_public_id"),
            postgresql_include=[],
            postgresql_nulls_not_distinct=False,
        ),
    )
    op.create_index(
        op.f("ix_narratives_state_activity"),
        "narratives",
        ["state", "last_activity_at"],
        unique=False,
    )
    op.create_foreign_key(
        op.f("fk_content_extractions_narrative_id_narratives"),
        "content_extractions",
        "narratives",
        ["narrative_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_table(
        "processing_profiles",
        sa.Column(
            "id",
            sa.BIGINT(),
            sa.Identity(
                always=False,
                start=1,
                increment=1,
                minvalue=1,
                maxvalue=9223372036854775807,
                cycle=False,
                cache=1,
            ),
            autoincrement=True,
            nullable=False,
        ),
        sa.Column("version", sa.INTEGER(), autoincrement=False, nullable=False),
        sa.Column(
            "settings", postgresql.JSONB(astext_type=sa.Text()), autoincrement=False, nullable=False
        ),
        sa.Column(
            "active",
            sa.BOOLEAN(),
            server_default=sa.text("false"),
            autoincrement=False,
            nullable=False,
        ),
        sa.Column("based_on_version", sa.INTEGER(), autoincrement=False, nullable=True),
        sa.Column("author", sa.TEXT(), autoincrement=False, nullable=False),
        sa.Column("reason", sa.TEXT(), autoincrement=False, nullable=False),
        sa.Column(
            "created_at",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            autoincrement=False,
            nullable=False,
        ),
        sa.Column(
            "activated_at", postgresql.TIMESTAMP(timezone=True), autoincrement=False, nullable=True
        ),
        sa.Column("activated_by", sa.TEXT(), autoincrement=False, nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_processing_profiles")),
        sa.UniqueConstraint(
            "version",
            name=op.f("uq_processing_profiles_version"),
            postgresql_include=[],
            postgresql_nulls_not_distinct=False,
        ),
    )
    op.create_index(
        op.f("uq_processing_profiles_active"),
        "processing_profiles",
        ["active"],
        unique=True,
        postgresql_where="active",
    )
    op.create_table(
        "narrative_groups",
        sa.Column("narrative_id", sa.BIGINT(), autoincrement=False, nullable=False),
        sa.Column("group_id", sa.BIGINT(), autoincrement=False, nullable=False),
        sa.Column(
            "added_at",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            autoincrement=False,
            nullable=False,
        ),
        sa.Column(
            "removed_at", postgresql.TIMESTAMP(timezone=True), autoincrement=False, nullable=True
        ),
        sa.Column(
            "signals",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            autoincrement=False,
            nullable=False,
        ),
        sa.Column("reason", sa.TEXT(), autoincrement=False, nullable=True),
        sa.ForeignKeyConstraint(
            ["group_id"],
            ["claim_groups.id"],
            name=op.f("fk_narrative_groups_group_id_claim_groups"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["narrative_id"],
            ["narratives.id"],
            name=op.f("fk_narrative_groups_narrative_id_narratives"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "narrative_id", "group_id", "added_at", name=op.f("pk_narrative_groups")
        ),
    )
    op.create_index(
        op.f("uq_narrative_groups_active_group"),
        "narrative_groups",
        ["group_id"],
        unique=True,
        postgresql_where="(removed_at IS NULL)",
    )
    op.create_table(
        "narrative_stats",
        sa.Column("narrative_id", sa.BIGINT(), autoincrement=False, nullable=False),
        sa.Column("span", sa.TEXT(), autoincrement=False, nullable=False),
        sa.Column(
            "window_end", postgresql.TIMESTAMP(timezone=True), autoincrement=False, nullable=False
        ),
        sa.Column("posts", sa.INTEGER(), autoincrement=False, nullable=False),
        sa.Column("flow_posts", sa.INTEGER(), autoincrement=False, nullable=False),
        sa.Column("share", sa.DOUBLE_PRECISION(precision=53), autoincrement=False, nullable=False),
        sa.Column("accounts", sa.INTEGER(), autoincrement=False, nullable=False),
        sa.Column("platforms", sa.SMALLINT(), autoincrement=False, nullable=False),
        sa.Column(
            "reach", sa.BIGINT(), server_default=sa.text("0"), autoincrement=False, nullable=False
        ),
        sa.Column("score", sa.DOUBLE_PRECISION(precision=53), autoincrement=False, nullable=False),
        sa.CheckConstraint(
            "span = ANY (ARRAY['5m'::text, '1h'::text, '6h'::text])",
            name=op.f("ck_narrative_stats_span"),
        ),
        sa.ForeignKeyConstraint(
            ["narrative_id"],
            ["narratives.id"],
            name=op.f("fk_narrative_stats_narrative_id_narratives"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "narrative_id", "span", "window_end", name=op.f("pk_narrative_stats")
        ),
    )
    op.create_index(
        op.f("ix_narrative_stats_window_end"), "narrative_stats", ["window_end"], unique=False
    )
    op.create_table(
        "confidence_models",
        sa.Column(
            "id",
            sa.BIGINT(),
            sa.Identity(
                always=False,
                start=1,
                increment=1,
                minvalue=1,
                maxvalue=9223372036854775807,
                cycle=False,
                cache=1,
            ),
            autoincrement=True,
            nullable=False,
        ),
        sa.Column("kind", sa.TEXT(), autoincrement=False, nullable=False),
        sa.Column(
            "coefficients",
            postgresql.JSONB(astext_type=sa.Text()),
            autoincrement=False,
            nullable=False,
        ),
        sa.Column(
            "metrics",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            autoincrement=False,
            nullable=False,
        ),
        sa.Column("reviews", sa.INTEGER(), autoincrement=False, nullable=False),
        sa.Column("refusals", sa.INTEGER(), autoincrement=False, nullable=False),
        sa.Column(
            "active",
            sa.BOOLEAN(),
            server_default=sa.text("false"),
            autoincrement=False,
            nullable=False,
        ),
        sa.Column(
            "created_at",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            autoincrement=False,
            nullable=False,
        ),
        sa.Column(
            "activated_at", postgresql.TIMESTAMP(timezone=True), autoincrement=False, nullable=True
        ),
        sa.Column("activated_by", sa.TEXT(), autoincrement=False, nullable=True),
        sa.CheckConstraint(
            "kind = ANY (ARRAY['reduced'::text, 'full'::text])",
            name=op.f("ck_confidence_models_kind"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_confidence_models")),
    )
    op.create_index(
        op.f("uq_confidence_models_active"),
        "confidence_models",
        ["active"],
        unique=True,
        postgresql_where="active",
    )
    op.create_table(
        "router_models",
        sa.Column(
            "id",
            sa.BIGINT(),
            sa.Identity(
                always=False,
                start=1,
                increment=1,
                minvalue=1,
                maxvalue=9223372036854775807,
                cycle=False,
                cache=1,
            ),
            autoincrement=True,
            nullable=False,
        ),
        sa.Column("version", sa.INTEGER(), autoincrement=False, nullable=False),
        sa.Column("embedding_model", sa.TEXT(), autoincrement=False, nullable=False),
        sa.Column("dims", sa.INTEGER(), autoincrement=False, nullable=False),
        sa.Column(
            "weights",
            postgresql.ARRAY(sa.DOUBLE_PRECISION(precision=53)),
            autoincrement=False,
            nullable=False,
        ),
        sa.Column("bias", sa.DOUBLE_PRECISION(precision=53), autoincrement=False, nullable=False),
        sa.Column(
            "metrics",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            autoincrement=False,
            nullable=False,
        ),
        sa.Column("sample_size", sa.INTEGER(), autoincrement=False, nullable=False),
        sa.Column(
            "active",
            sa.BOOLEAN(),
            server_default=sa.text("false"),
            autoincrement=False,
            nullable=False,
        ),
        sa.Column(
            "trained_at",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            autoincrement=False,
            nullable=False,
        ),
        sa.Column(
            "activated_at", postgresql.TIMESTAMP(timezone=True), autoincrement=False, nullable=True
        ),
        sa.Column("activated_by", sa.TEXT(), autoincrement=False, nullable=True),
        sa.CheckConstraint(
            "cardinality(weights) = dims", name=op.f("ck_router_models_weights_dims")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_router_models")),
        sa.UniqueConstraint(
            "version",
            name=op.f("uq_router_models_version"),
            postgresql_include=[],
            postgresql_nulls_not_distinct=False,
        ),
    )
    op.create_index(
        op.f("uq_router_models_active"),
        "router_models",
        ["active"],
        unique=True,
        postgresql_where="active",
    )
    op.create_table(
        "narrative_events",
        sa.Column(
            "id",
            sa.BIGINT(),
            sa.Identity(
                always=False,
                start=1,
                increment=1,
                minvalue=1,
                maxvalue=9223372036854775807,
                cycle=False,
                cache=1,
            ),
            autoincrement=True,
            nullable=False,
        ),
        sa.Column("narrative_id", sa.BIGINT(), autoincrement=False, nullable=False),
        sa.Column("kind", sa.TEXT(), autoincrement=False, nullable=False),
        sa.Column("other_narrative_id", sa.BIGINT(), autoincrement=False, nullable=True),
        sa.Column(
            "group_ids",
            postgresql.ARRAY(sa.BIGINT()),
            server_default=sa.text("'{}'::bigint[]"),
            autoincrement=False,
            nullable=False,
        ),
        sa.Column("from_state", sa.TEXT(), autoincrement=False, nullable=True),
        sa.Column("to_state", sa.TEXT(), autoincrement=False, nullable=True),
        sa.Column("actor", sa.TEXT(), autoincrement=False, nullable=False),
        sa.Column("reason", sa.TEXT(), autoincrement=False, nullable=True),
        sa.Column(
            "data",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            autoincrement=False,
            nullable=False,
        ),
        sa.Column(
            "created_at",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            autoincrement=False,
            nullable=False,
        ),
        sa.CheckConstraint(
            "kind = ANY (ARRAY['created'::text, 'attached'::text, 'detached'::text, 'merged'::text, 'split'::text, 'state_changed'::text, 'medoids_changed'::text, 'title_set'::text, 'closed'::text])",
            name=op.f("ck_narrative_events_kind"),
        ),
        sa.ForeignKeyConstraint(
            ["narrative_id"],
            ["narratives.id"],
            name=op.f("fk_narrative_events_narrative_id_narratives"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["other_narrative_id"],
            ["narratives.id"],
            name=op.f("fk_narrative_events_other_narrative_id_narratives"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_narrative_events")),
    )
    op.create_index(
        op.f("ix_narrative_events_narrative"),
        "narrative_events",
        ["narrative_id", "created_at"],
        unique=False,
    )
    op.create_table(
        "level_overrides",
        sa.Column(
            "id",
            sa.BIGINT(),
            sa.Identity(
                always=False,
                start=1,
                increment=1,
                minvalue=1,
                maxvalue=9223372036854775807,
                cycle=False,
                cache=1,
            ),
            autoincrement=True,
            nullable=False,
        ),
        sa.Column(
            "public_id",
            sa.UUID(),
            server_default=sa.text("gen_random_uuid()"),
            autoincrement=False,
            nullable=False,
        ),
        sa.Column("target_type", sa.TEXT(), autoincrement=False, nullable=False),
        sa.Column("target_id", sa.BIGINT(), autoincrement=False, nullable=False),
        sa.Column("level", sa.TEXT(), autoincrement=False, nullable=False),
        sa.Column(
            "expires_at", postgresql.TIMESTAMP(timezone=True), autoincrement=False, nullable=False
        ),
        sa.Column("author", sa.TEXT(), autoincrement=False, nullable=False),
        sa.Column("reason", sa.TEXT(), autoincrement=False, nullable=False),
        sa.Column(
            "revoked_at", postgresql.TIMESTAMP(timezone=True), autoincrement=False, nullable=True
        ),
        sa.Column("revoked_by", sa.TEXT(), autoincrement=False, nullable=True),
        sa.Column(
            "created_at",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            autoincrement=False,
            nullable=False,
        ),
        sa.CheckConstraint(
            "level = ANY (ARRAY['N0'::text, 'N1'::text, 'N2'::text, 'N3'::text, 'N4'::text])",
            name=op.f("ck_level_overrides_level"),
        ),
        sa.CheckConstraint(
            "target_type = ANY (ARRAY['content'::text, 'group'::text, 'account'::text])",
            name=op.f("ck_level_overrides_target_type"),
        ),
        sa.CheckConstraint(
            "char_length(reason) > 0", name=op.f("ck_level_overrides_reason_required")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_level_overrides")),
        sa.UniqueConstraint(
            "public_id",
            name=op.f("uq_level_overrides_public_id"),
            postgresql_include=[],
            postgresql_nulls_not_distinct=False,
        ),
    )
    op.create_index(
        op.f("ix_level_overrides_target"),
        "level_overrides",
        ["target_type", "target_id", "expires_at"],
        unique=False,
    )
    op.create_table(
        "narrative_novelty",
        sa.Column("narrative_id", sa.BIGINT(), autoincrement=False, nullable=False),
        sa.Column("fingerprint", sa.TEXT(), autoincrement=False, nullable=False),
        sa.Column("kind", sa.TEXT(), autoincrement=False, nullable=False),
        sa.Column(
            "posts", sa.INTEGER(), server_default=sa.text("0"), autoincrement=False, nullable=False
        ),
        sa.Column(
            "accounts",
            sa.INTEGER(),
            server_default=sa.text("0"),
            autoincrement=False,
            nullable=False,
        ),
        sa.Column(
            "account_ids",
            postgresql.ARRAY(sa.BIGINT()),
            server_default=sa.text("'{}'::bigint[]"),
            autoincrement=False,
            nullable=False,
        ),
        sa.Column("best_content_id", sa.BIGINT(), autoincrement=False, nullable=True),
        sa.Column(
            "best_engagement",
            sa.BIGINT(),
            server_default=sa.text("0"),
            autoincrement=False,
            nullable=False,
        ),
        sa.Column(
            "forced_at", postgresql.TIMESTAMP(timezone=True), autoincrement=False, nullable=True
        ),
        sa.Column(
            "first_seen_at",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            autoincrement=False,
            nullable=False,
        ),
        sa.Column(
            "last_seen_at",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            autoincrement=False,
            nullable=False,
        ),
        sa.CheckConstraint(
            "kind = ANY (ARRAY['number'::text, 'link'::text, 'mention'::text, 'media'::text, 'entity'::text])",
            name=op.f("ck_narrative_novelty_kind"),
        ),
        sa.ForeignKeyConstraint(
            ["best_content_id"],
            ["content_items.id"],
            name=op.f("fk_narrative_novelty_best_content_id_content_items"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["narrative_id"],
            ["narratives.id"],
            name=op.f("fk_narrative_novelty_narrative_id_narratives"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("narrative_id", "fingerprint", name=op.f("pk_narrative_novelty")),
    )
    op.create_table(
        "scheduler_runs",
        sa.Column(
            "id",
            sa.BIGINT(),
            sa.Identity(
                always=False,
                start=1,
                increment=1,
                minvalue=1,
                maxvalue=9223372036854775807,
                cycle=False,
                cache=1,
            ),
            autoincrement=True,
            nullable=False,
        ),
        sa.Column(
            "started_at",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            autoincrement=False,
            nullable=False,
        ),
        sa.Column(
            "finished_at", postgresql.TIMESTAMP(timezone=True), autoincrement=False, nullable=True
        ),
        sa.Column(
            "rate_per_hour", sa.DOUBLE_PRECISION(precision=53), autoincrement=False, nullable=False
        ),
        sa.Column("interval_s", sa.INTEGER(), autoincrement=False, nullable=False),
        sa.Column(
            "stats",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            autoincrement=False,
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_scheduler_runs")),
    )
    op.create_index(
        op.f("ix_scheduler_runs_started"), "scheduler_runs", ["started_at"], unique=False
    )
