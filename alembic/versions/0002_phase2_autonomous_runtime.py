"""Phase 2 autonomous runtime, discovery, and intelligence analysis tables.

Revision ID: 0002_phase2_autonomous_runtime
Revises: 0001_initial_core_registry
Create Date: 2026-12-29 20:10:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0002_phase2_autonomous_runtime"
down_revision: str | Sequence[str] | None = "0001_initial_core_registry"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _json_type() -> sa.types.TypeEngine:
    return sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.String()), "postgresql")


def _decimal_type(precision: int, scale: int) -> sa.types.TypeEngine:
    return sa.Numeric(precision=precision, scale=scale).with_variant(
        sa.String(precision + 8), "sqlite"
    )


def upgrade() -> None:
    json_type = _json_type()

    op.create_table(
        "ingestion_jobs",
        sa.Column("id", sa.String(length=128), nullable=False),
        sa.Column("adapter_name", sa.String(length=128), nullable=False),
        sa.Column("source_id", sa.String(length=128), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("interval_seconds", sa.Integer(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("requires_credentials", sa.Boolean(), nullable=False),
        sa.Column("credentials_configured", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_success_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("next_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("consecutive_failures", sa.Integer(), nullable=False),
        sa.Column("total_runs", sa.Integer(), nullable=False),
        sa.Column("total_failures", sa.Integer(), nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("config", json_type, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["data_sources.id"],
            name=op.f("fk_ingestion_jobs_source_id_data_sources"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ingestion_jobs")),
    )
    op.create_index(op.f("ix_ingestion_jobs_adapter_name"), "ingestion_jobs", ["adapter_name"])
    op.create_index(op.f("ix_ingestion_jobs_enabled"), "ingestion_jobs", ["enabled"])
    op.create_index(op.f("ix_ingestion_jobs_next_run_at"), "ingestion_jobs", ["next_run_at"])
    op.create_index(op.f("ix_ingestion_jobs_source_id"), "ingestion_jobs", ["source_id"])
    op.create_index(op.f("ix_ingestion_jobs_status"), "ingestion_jobs", ["status"])

    op.create_table(
        "ingestion_runs",
        sa.Column("id", sa.String(length=128), nullable=False),
        sa.Column("job_id", sa.String(length=128), nullable=False),
        sa.Column("source_id", sa.String(length=128), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("records_fetched", sa.Integer(), nullable=False),
        sa.Column("records_created", sa.Integer(), nullable=False),
        sa.Column("records_updated", sa.Integer(), nullable=False),
        sa.Column("records_deduplicated", sa.Integer(), nullable=False),
        sa.Column("discoveries_created", sa.Integer(), nullable=False),
        sa.Column("events_processed", sa.Integer(), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("details", json_type, nullable=False),
        sa.ForeignKeyConstraint(
            ["job_id"],
            ["ingestion_jobs.id"],
            name=op.f("fk_ingestion_runs_job_id_ingestion_jobs"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["data_sources.id"],
            name=op.f("fk_ingestion_runs_source_id_data_sources"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ingestion_runs")),
    )
    op.create_index(op.f("ix_ingestion_runs_job_id"), "ingestion_runs", ["job_id"])
    op.create_index(op.f("ix_ingestion_runs_source_id"), "ingestion_runs", ["source_id"])
    op.create_index(op.f("ix_ingestion_runs_started_at"), "ingestion_runs", ["started_at"])
    op.create_index(op.f("ix_ingestion_runs_status"), "ingestion_runs", ["status"])

    op.create_table(
        "discovery_candidates",
        sa.Column("id", sa.String(length=128), nullable=False),
        sa.Column("source_id", sa.String(length=128), nullable=False),
        sa.Column("entity_type", sa.String(length=32), nullable=False),
        sa.Column("external_identifier", sa.String(length=255), nullable=False),
        sa.Column("proposed_canonical_id", sa.String(length=128), nullable=False),
        sa.Column("proposed_name", sa.String(length=255), nullable=False),
        sa.Column("resolution_status", sa.String(length=32), nullable=False),
        sa.Column("resolved_entity_id", sa.String(length=128), nullable=True),
        sa.Column("confidence", _decimal_type(5, 4), nullable=False),
        sa.Column("ambiguity_reason", sa.Text(), nullable=True),
        sa.Column("evidence", json_type, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["data_sources.id"],
            name=op.f("fk_discovery_candidates_source_id_data_sources"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_discovery_candidates")),
        sa.UniqueConstraint(
            "source_id",
            "entity_type",
            "external_identifier",
            name="uq_discovery_candidates_source_type_ext",
        ),
    )
    op.create_index(
        op.f("ix_discovery_candidates_entity_type"), "discovery_candidates", ["entity_type"]
    )
    op.create_index(
        op.f("ix_discovery_candidates_external_identifier"),
        "discovery_candidates",
        ["external_identifier"],
    )
    op.create_index(
        op.f("ix_discovery_candidates_resolution_status"),
        "discovery_candidates",
        ["resolution_status"],
    )
    op.create_index(
        op.f("ix_discovery_candidates_resolved_entity_id"),
        "discovery_candidates",
        ["resolved_entity_id"],
    )
    op.create_index(
        op.f("ix_discovery_candidates_source_id"), "discovery_candidates", ["source_id"]
    )

    op.create_table(
        "intelligence_analyses",
        sa.Column("id", sa.String(length=128), nullable=False),
        sa.Column("analysis_type", sa.String(length=64), nullable=False),
        sa.Column("subject_type", sa.String(length=32), nullable=True),
        sa.Column("subject_id", sa.String(length=128), nullable=True),
        sa.Column("trigger_event_id", sa.String(length=128), nullable=True),
        sa.Column("question", sa.Text(), nullable=True),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("epistemic_status", sa.String(length=64), nullable=False),
        sa.Column("confidence", _decimal_type(5, 4), nullable=False),
        sa.Column("verified_facts", json_type, nullable=False),
        sa.Column("hypotheses", json_type, nullable=False),
        sa.Column("uncertainties", json_type, nullable=False),
        sa.Column("source_ids", json_type, nullable=False),
        sa.Column("reasoning_trace", json_type, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["trigger_event_id"],
            ["events.id"],
            name=op.f("fk_intelligence_analyses_trigger_event_id_events"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_intelligence_analyses")),
    )
    op.create_index(
        op.f("ix_intelligence_analyses_analysis_type"),
        "intelligence_analyses",
        ["analysis_type"],
    )
    op.create_index(
        op.f("ix_intelligence_analyses_created_at"), "intelligence_analyses", ["created_at"]
    )
    op.create_index(
        op.f("ix_intelligence_analyses_subject_id"), "intelligence_analyses", ["subject_id"]
    )
    op.create_index(
        op.f("ix_intelligence_analyses_subject_type"), "intelligence_analyses", ["subject_type"]
    )
    op.create_index(
        op.f("ix_intelligence_analyses_trigger_event_id"),
        "intelligence_analyses",
        ["trigger_event_id"],
    )

    op.create_table(
        "event_reactions",
        sa.Column("id", sa.String(length=128), nullable=False),
        sa.Column("event_id", sa.String(length=128), nullable=False),
        sa.Column("subject_type", sa.String(length=32), nullable=False),
        sa.Column("subject_id", sa.String(length=128), nullable=False),
        sa.Column("metric", sa.String(length=128), nullable=False),
        sa.Column("baseline_observation_id", sa.String(length=128), nullable=True),
        sa.Column("reaction_observation_id", sa.String(length=128), nullable=True),
        sa.Column("baseline_value", _decimal_type(38, 18), nullable=True),
        sa.Column("reaction_value", _decimal_type(38, 18), nullable=True),
        sa.Column("pct_change", _decimal_type(20, 8), nullable=True),
        sa.Column("window_hours", sa.Integer(), nullable=False),
        sa.Column("epistemic_status", sa.String(length=64), nullable=False),
        sa.Column("historical_precedent", json_type, nullable=False),
        sa.Column("evaluated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["baseline_observation_id"],
            ["observations.id"],
            name=op.f("fk_event_reactions_baseline_observation_id_observations"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["events.id"],
            name=op.f("fk_event_reactions_event_id_events"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["reaction_observation_id"],
            ["observations.id"],
            name=op.f("fk_event_reactions_reaction_observation_id_observations"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_event_reactions")),
    )
    op.create_index(op.f("ix_event_reactions_evaluated_at"), "event_reactions", ["evaluated_at"])
    op.create_index(op.f("ix_event_reactions_event_id"), "event_reactions", ["event_id"])
    op.create_index("ix_event_reactions_subject", "event_reactions", ["subject_type", "subject_id"])


def downgrade() -> None:
    op.drop_index("ix_event_reactions_subject", table_name="event_reactions")
    op.drop_table("event_reactions")
    op.drop_table("intelligence_analyses")
    op.drop_table("discovery_candidates")
    op.drop_table("ingestion_runs")
    op.drop_table("ingestion_jobs")
