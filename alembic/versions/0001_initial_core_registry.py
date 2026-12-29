"""Initial Phase 1 canonical intelligence registry schema.

Revision ID: 0001_initial_core_registry
Revises:
Create Date: 2026-12-29 15:35:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0001_initial_core_registry"
down_revision: str | Sequence[str] | None = None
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
        "data_sources",
        sa.Column("id", sa.String(length=128), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("source_type", sa.String(length=64), nullable=False),
        sa.Column("publisher", sa.String(length=255), nullable=True),
        sa.Column("url", sa.String(length=1024), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("reliability_tier", sa.String(length=64), nullable=False),
        sa.Column("default_evidence_status", sa.String(length=64), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("metadata", json_type, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_data_sources")),
    )
    op.create_index(op.f("ix_data_sources_is_active"), "data_sources", ["is_active"])
    op.create_index(op.f("ix_data_sources_name"), "data_sources", ["name"])
    op.create_index(
        op.f("ix_data_sources_reliability_tier"), "data_sources", ["reliability_tier"]
    )
    op.create_index(op.f("ix_data_sources_source_type"), "data_sources", ["source_type"])

    op.create_table(
        "issuers",
        sa.Column("id", sa.String(length=128), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("legal_name", sa.String(length=255), nullable=True),
        sa.Column("issuer_type", sa.String(length=64), nullable=False),
        sa.Column("jurisdiction", sa.String(length=64), nullable=True),
        sa.Column("website", sa.String(length=1024), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("identifiers", json_type, nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("source_id", sa.String(length=128), nullable=True),
        sa.Column("metadata", json_type, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["data_sources.id"],
            name=op.f("fk_issuers_source_id_data_sources"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_issuers")),
    )
    op.create_index(op.f("ix_issuers_issuer_type"), "issuers", ["issuer_type"])
    op.create_index(op.f("ix_issuers_jurisdiction"), "issuers", ["jurisdiction"])
    op.create_index(op.f("ix_issuers_name"), "issuers", ["name"])
    op.create_index(op.f("ix_issuers_source_id"), "issuers", ["source_id"])
    op.create_index(op.f("ix_issuers_status"), "issuers", ["status"])

    op.create_table(
        "assets",
        sa.Column("id", sa.String(length=128), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("asset_class", sa.String(length=64), nullable=False),
        sa.Column("issuer_id", sa.String(length=128), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("identifiers", json_type, nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("source_id", sa.String(length=128), nullable=True),
        sa.Column("metadata", json_type, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["issuer_id"],
            ["issuers.id"],
            name=op.f("fk_assets_issuer_id_issuers"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["data_sources.id"],
            name=op.f("fk_assets_source_id_data_sources"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_assets")),
    )
    op.create_index(op.f("ix_assets_asset_class"), "assets", ["asset_class"])
    op.create_index(op.f("ix_assets_issuer_id"), "assets", ["issuer_id"])
    op.create_index(op.f("ix_assets_name"), "assets", ["name"])
    op.create_index(op.f("ix_assets_source_id"), "assets", ["source_id"])
    op.create_index(op.f("ix_assets_status"), "assets", ["status"])

    op.create_table(
        "instruments",
        sa.Column("id", sa.String(length=128), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("kind", sa.String(length=64), nullable=False),
        sa.Column("symbol", sa.String(length=64), nullable=True),
        sa.Column("issuer_id", sa.String(length=128), nullable=True),
        sa.Column("custodian_id", sa.String(length=128), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("identifiers", json_type, nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("source_id", sa.String(length=128), nullable=True),
        sa.Column("metadata", json_type, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["custodian_id"],
            ["issuers.id"],
            name=op.f("fk_instruments_custodian_id_issuers"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["issuer_id"],
            ["issuers.id"],
            name=op.f("fk_instruments_issuer_id_issuers"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["data_sources.id"],
            name=op.f("fk_instruments_source_id_data_sources"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_instruments")),
    )
    op.create_index(op.f("ix_instruments_custodian_id"), "instruments", ["custodian_id"])
    op.create_index(op.f("ix_instruments_issuer_id"), "instruments", ["issuer_id"])
    op.create_index(op.f("ix_instruments_kind"), "instruments", ["kind"])
    op.create_index(op.f("ix_instruments_name"), "instruments", ["name"])
    op.create_index(op.f("ix_instruments_source_id"), "instruments", ["source_id"])
    op.create_index(op.f("ix_instruments_status"), "instruments", ["status"])
    op.create_index(op.f("ix_instruments_symbol"), "instruments", ["symbol"])

    op.create_table(
        "instrument_assets",
        sa.Column("instrument_id", sa.String(length=128), nullable=False),
        sa.Column("asset_id", sa.String(length=128), nullable=False),
        sa.Column("relationship_role", sa.String(length=64), nullable=False),
        sa.Column("weight", _decimal_type(20, 10), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["asset_id"],
            ["assets.id"],
            name=op.f("fk_instrument_assets_asset_id_assets"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["instrument_id"],
            ["instruments.id"],
            name=op.f("fk_instrument_assets_instrument_id_instruments"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("instrument_id", "asset_id", name=op.f("pk_instrument_assets")),
    )
    op.create_index("ix_instrument_assets_asset_id", "instrument_assets", ["asset_id"])

    op.create_table(
        "venues",
        sa.Column("id", sa.String(length=128), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("venue_type", sa.String(length=64), nullable=False),
        sa.Column("mic", sa.String(length=16), nullable=True),
        sa.Column("jurisdiction", sa.String(length=64), nullable=True),
        sa.Column("website", sa.String(length=1024), nullable=True),
        sa.Column("timezone", sa.String(length=64), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("operator_issuer_id", sa.String(length=128), nullable=True),
        sa.Column("identifiers", json_type, nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("source_id", sa.String(length=128), nullable=True),
        sa.Column("metadata", json_type, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["operator_issuer_id"],
            ["issuers.id"],
            name=op.f("fk_venues_operator_issuer_id_issuers"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["data_sources.id"],
            name=op.f("fk_venues_source_id_data_sources"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_venues")),
    )
    op.create_index(op.f("ix_venues_jurisdiction"), "venues", ["jurisdiction"])
    op.create_index(op.f("ix_venues_mic"), "venues", ["mic"])
    op.create_index(op.f("ix_venues_name"), "venues", ["name"])
    op.create_index(op.f("ix_venues_operator_issuer_id"), "venues", ["operator_issuer_id"])
    op.create_index(op.f("ix_venues_source_id"), "venues", ["source_id"])
    op.create_index(op.f("ix_venues_status"), "venues", ["status"])
    op.create_index(op.f("ix_venues_venue_type"), "venues", ["venue_type"])

    op.create_table(
        "markets",
        sa.Column("id", sa.String(length=128), nullable=False),
        sa.Column("instrument_id", sa.String(length=128), nullable=False),
        sa.Column("venue_id", sa.String(length=128), nullable=False),
        sa.Column("quote_currency", sa.String(length=32), nullable=False),
        sa.Column("quote_asset_id", sa.String(length=128), nullable=True),
        sa.Column("venue_symbol", sa.String(length=128), nullable=True),
        sa.Column("market_type", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("source_id", sa.String(length=128), nullable=True),
        sa.Column("metadata", json_type, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["instrument_id"],
            ["instruments.id"],
            name=op.f("fk_markets_instrument_id_instruments"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["quote_asset_id"],
            ["assets.id"],
            name=op.f("fk_markets_quote_asset_id_assets"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["data_sources.id"],
            name=op.f("fk_markets_source_id_data_sources"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["venue_id"],
            ["venues.id"],
            name=op.f("fk_markets_venue_id_venues"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_markets")),
        sa.UniqueConstraint(
            "instrument_id",
            "venue_id",
            "quote_currency",
            "market_type",
            name="uq_markets_instrument_venue_quote_type",
        ),
    )
    op.create_index(op.f("ix_markets_instrument_id"), "markets", ["instrument_id"])
    op.create_index(op.f("ix_markets_market_type"), "markets", ["market_type"])
    op.create_index(op.f("ix_markets_quote_asset_id"), "markets", ["quote_asset_id"])
    op.create_index(op.f("ix_markets_quote_currency"), "markets", ["quote_currency"])
    op.create_index(op.f("ix_markets_source_id"), "markets", ["source_id"])
    op.create_index(op.f("ix_markets_status"), "markets", ["status"])
    op.create_index(op.f("ix_markets_venue_id"), "markets", ["venue_id"])
    op.create_index(op.f("ix_markets_venue_symbol"), "markets", ["venue_symbol"])

    op.create_table(
        "observations",
        sa.Column("id", sa.String(length=128), nullable=False),
        sa.Column("subject_type", sa.String(length=32), nullable=False),
        sa.Column("subject_id", sa.String(length=128), nullable=False),
        sa.Column("metric", sa.String(length=128), nullable=False),
        sa.Column("value", _decimal_type(38, 18), nullable=False),
        sa.Column("unit", sa.String(length=64), nullable=True),
        sa.Column("source_id", sa.String(length=128), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("evidence_status", sa.String(length=64), nullable=False),
        sa.Column("information_kind", sa.String(length=64), nullable=False),
        sa.Column("supersedes_observation_id", sa.String(length=128), nullable=True),
        sa.Column("is_test_fixture", sa.Boolean(), nullable=False),
        sa.Column("metadata", json_type, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["data_sources.id"],
            name=op.f("fk_observations_source_id_data_sources"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["supersedes_observation_id"],
            ["observations.id"],
            name=op.f("fk_observations_supersedes_observation_id_observations"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_observations")),
    )
    op.create_index(op.f("ix_observations_evidence_status"), "observations", ["evidence_status"])
    op.create_index(
        op.f("ix_observations_information_kind"), "observations", ["information_kind"]
    )
    op.create_index(op.f("ix_observations_is_test_fixture"), "observations", ["is_test_fixture"])
    op.create_index(op.f("ix_observations_metric"), "observations", ["metric"])
    op.create_index(op.f("ix_observations_observed_at"), "observations", ["observed_at"])
    op.create_index(op.f("ix_observations_received_at"), "observations", ["received_at"])
    op.create_index(op.f("ix_observations_source_id"), "observations", ["source_id"])
    op.create_index(
        "ix_observations_subject_metric_observed",
        "observations",
        ["subject_type", "subject_id", "metric", "observed_at"],
    )
    op.create_index(
        "ix_observations_subject_received",
        "observations",
        ["subject_type", "subject_id", "received_at"],
    )

    op.create_table(
        "events",
        sa.Column("id", sa.String(length=128), nullable=False),
        sa.Column("title", sa.String(length=512), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("region", sa.String(length=128), nullable=True),
        sa.Column("severity", sa.String(length=32), nullable=True),
        sa.Column("evidence_status", sa.String(length=64), nullable=False),
        sa.Column("information_kind", sa.String(length=64), nullable=False),
        sa.Column("is_test_fixture", sa.Boolean(), nullable=False),
        sa.Column("metadata", json_type, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_events")),
    )
    op.create_index(op.f("ix_events_category"), "events", ["category"])
    op.create_index(op.f("ix_events_evidence_status"), "events", ["evidence_status"])
    op.create_index(op.f("ix_events_is_test_fixture"), "events", ["is_test_fixture"])
    op.create_index(op.f("ix_events_occurred_at"), "events", ["occurred_at"])
    op.create_index(op.f("ix_events_recorded_at"), "events", ["recorded_at"])
    op.create_index(op.f("ix_events_region"), "events", ["region"])
    op.create_index(op.f("ix_events_severity"), "events", ["severity"])
    op.create_index(op.f("ix_events_title"), "events", ["title"])

    op.create_table(
        "event_sources",
        sa.Column("event_id", sa.String(length=128), nullable=False),
        sa.Column("source_id", sa.String(length=128), nullable=False),
        sa.Column("reference_url", sa.String(length=1024), nullable=True),
        sa.Column("cited_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("excerpt", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["events.id"],
            name=op.f("fk_event_sources_event_id_events"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["data_sources.id"],
            name=op.f("fk_event_sources_source_id_data_sources"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("event_id", "source_id", name=op.f("pk_event_sources")),
    )
    op.create_index("ix_event_sources_source_id", "event_sources", ["source_id"])

    op.create_table(
        "event_entities",
        sa.Column("event_id", sa.String(length=128), nullable=False),
        sa.Column("entity_type", sa.String(length=32), nullable=False),
        sa.Column("entity_id", sa.String(length=128), nullable=False),
        sa.Column("relationship_type", sa.String(length=64), nullable=False),
        sa.Column("epistemic_status", sa.String(length=64), nullable=False),
        sa.Column("confidence", _decimal_type(5, 4), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["events.id"],
            name=op.f("fk_event_entities_event_id_events"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "event_id",
            "entity_type",
            "entity_id",
            "relationship_type",
            name=op.f("pk_event_entities"),
        ),
    )
    op.create_index("ix_event_entities_entity", "event_entities", ["entity_type", "entity_id"])


def downgrade() -> None:
    op.drop_index("ix_event_entities_entity", table_name="event_entities")
    op.drop_table("event_entities")
    op.drop_index("ix_event_sources_source_id", table_name="event_sources")
    op.drop_table("event_sources")
    op.drop_table("events")
    op.drop_index("ix_observations_subject_received", table_name="observations")
    op.drop_index("ix_observations_subject_metric_observed", table_name="observations")
    op.drop_table("observations")
    op.drop_table("markets")
    op.drop_table("venues")
    op.drop_index("ix_instrument_assets_asset_id", table_name="instrument_assets")
    op.drop_table("instrument_assets")
    op.drop_table("instruments")
    op.drop_table("assets")
    op.drop_table("issuers")
    op.drop_table("data_sources")
