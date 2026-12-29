"""Persistent SQLAlchemy ORM models for Outrun's canonical intelligence registry.

Entities modeled:
1. Data sources (provenance foundation)
2. Issuers (corporations, sovereigns, protocols, custodians)
3. Assets (underlying economic entities)
4. Instruments + InstrumentAsset relationships (many-to-many with roles/weights)
5. Venues (exchanges, DEXs, OTC venues)
6. Markets (instrument listed/traded on a venue in a quote currency)
7. Observations (append-only, bi-temporal sourced measurements/assertions)
8. Global events + EventSource provenance + EventEntity epistemic links
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base, ExactDecimal, JSONType, UTCDateTime


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class DataSourceRecord(Base):
    __tablename__ = "data_sources"

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    source_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    publisher: Mapped[str | None] = mapped_column(String(255), nullable=True)
    url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    reliability_tier: Mapped[str] = mapped_column(
        String(64), nullable=False, default="secondary_aggregator", index=True
    )
    default_evidence_status: Mapped[str] = mapped_column(
        String(64), nullable=False, default="observed"
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    extra_metadata: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSONType, nullable=False, default=dict
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime, nullable=False, default=utc_now, onupdate=utc_now
    )


class IssuerRecord(Base):
    __tablename__ = "issuers"

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    legal_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    issuer_type: Mapped[str] = mapped_column(
        String(64), nullable=False, default="corporation", index=True
    )
    jurisdiction: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    website: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    identifiers: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active", index=True)
    source_id: Mapped[str | None] = mapped_column(
        String(128), ForeignKey("data_sources.id", ondelete="SET NULL"), nullable=True, index=True
    )
    extra_metadata: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSONType, nullable=False, default=dict
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime, nullable=False, default=utc_now, onupdate=utc_now
    )

    source: Mapped[DataSourceRecord | None] = relationship("DataSourceRecord", lazy="joined")


class AssetRecord(Base):
    __tablename__ = "assets"

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    asset_class: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    issuer_id: Mapped[str | None] = mapped_column(
        String(128), ForeignKey("issuers.id", ondelete="SET NULL"), nullable=True, index=True
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    identifiers: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active", index=True)
    source_id: Mapped[str | None] = mapped_column(
        String(128), ForeignKey("data_sources.id", ondelete="SET NULL"), nullable=True, index=True
    )
    extra_metadata: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSONType, nullable=False, default=dict
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime, nullable=False, default=utc_now, onupdate=utc_now
    )

    issuer: Mapped[IssuerRecord | None] = relationship("IssuerRecord", lazy="joined")
    source: Mapped[DataSourceRecord | None] = relationship("DataSourceRecord", lazy="joined")
    instrument_links: Mapped[list[InstrumentAssetRecord]] = relationship(
        "InstrumentAssetRecord", back_populates="asset", cascade="all, delete-orphan"
    )


class InstrumentRecord(Base):
    __tablename__ = "instruments"

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    symbol: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    issuer_id: Mapped[str | None] = mapped_column(
        String(128), ForeignKey("issuers.id", ondelete="SET NULL"), nullable=True, index=True
    )
    custodian_id: Mapped[str | None] = mapped_column(
        String(128), ForeignKey("issuers.id", ondelete="SET NULL"), nullable=True, index=True
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    identifiers: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active", index=True)
    source_id: Mapped[str | None] = mapped_column(
        String(128), ForeignKey("data_sources.id", ondelete="SET NULL"), nullable=True, index=True
    )
    extra_metadata: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSONType, nullable=False, default=dict
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime, nullable=False, default=utc_now, onupdate=utc_now
    )

    issuer: Mapped[IssuerRecord | None] = relationship(
        "IssuerRecord", foreign_keys=[issuer_id], lazy="joined"
    )
    custodian: Mapped[IssuerRecord | None] = relationship(
        "IssuerRecord", foreign_keys=[custodian_id], lazy="joined"
    )
    source: Mapped[DataSourceRecord | None] = relationship("DataSourceRecord", lazy="joined")
    asset_links: Mapped[list[InstrumentAssetRecord]] = relationship(
        "InstrumentAssetRecord",
        back_populates="instrument",
        cascade="all, delete-orphan",
        order_by="InstrumentAssetRecord.created_at",
    )
    markets: Mapped[list[MarketRecord]] = relationship("MarketRecord", back_populates="instrument")


class InstrumentAssetRecord(Base):
    __tablename__ = "instrument_assets"

    instrument_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("instruments.id", ondelete="CASCADE"), primary_key=True
    )
    asset_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("assets.id", ondelete="RESTRICT"), primary_key=True
    )
    relationship_role: Mapped[str] = mapped_column(
        String(64), nullable=False, default="underlying"
    )
    weight: Mapped[Decimal | None] = mapped_column(ExactDecimal(20, 10), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)

    instrument: Mapped[InstrumentRecord] = relationship(
        "InstrumentRecord", back_populates="asset_links"
    )
    asset: Mapped[AssetRecord] = relationship("AssetRecord", back_populates="instrument_links")

    __table_args__ = (Index("ix_instrument_assets_asset_id", "asset_id"),)


class VenueRecord(Base):
    __tablename__ = "venues"

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    venue_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    mic: Mapped[str | None] = mapped_column(String(16), nullable=True, index=True)
    jurisdiction: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    website: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    timezone_name: Mapped[str | None] = mapped_column("timezone", String(64), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    operator_issuer_id: Mapped[str | None] = mapped_column(
        String(128), ForeignKey("issuers.id", ondelete="SET NULL"), nullable=True, index=True
    )
    identifiers: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active", index=True)
    source_id: Mapped[str | None] = mapped_column(
        String(128), ForeignKey("data_sources.id", ondelete="SET NULL"), nullable=True, index=True
    )
    extra_metadata: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSONType, nullable=False, default=dict
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime, nullable=False, default=utc_now, onupdate=utc_now
    )

    operator_issuer: Mapped[IssuerRecord | None] = relationship("IssuerRecord", lazy="joined")
    source: Mapped[DataSourceRecord | None] = relationship("DataSourceRecord", lazy="joined")
    markets: Mapped[list[MarketRecord]] = relationship("MarketRecord", back_populates="venue")


class MarketRecord(Base):
    __tablename__ = "markets"

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    instrument_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("instruments.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    venue_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("venues.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    quote_currency: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    quote_asset_id: Mapped[str | None] = mapped_column(
        String(128), ForeignKey("assets.id", ondelete="SET NULL"), nullable=True, index=True
    )
    venue_symbol: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    market_type: Mapped[str] = mapped_column(
        String(64), nullable=False, default="spot", index=True
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active", index=True)
    source_id: Mapped[str | None] = mapped_column(
        String(128), ForeignKey("data_sources.id", ondelete="SET NULL"), nullable=True, index=True
    )
    extra_metadata: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSONType, nullable=False, default=dict
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime, nullable=False, default=utc_now, onupdate=utc_now
    )

    instrument: Mapped[InstrumentRecord] = relationship(
        "InstrumentRecord", back_populates="markets", lazy="joined"
    )
    venue: Mapped[VenueRecord] = relationship(
        "VenueRecord", back_populates="markets", lazy="joined"
    )
    quote_asset: Mapped[AssetRecord | None] = relationship("AssetRecord", lazy="joined")
    source: Mapped[DataSourceRecord | None] = relationship("DataSourceRecord", lazy="joined")

    __table_args__ = (
        UniqueConstraint(
            "instrument_id",
            "venue_id",
            "quote_currency",
            "market_type",
            name="uq_markets_instrument_venue_quote_type",
        ),
    )


class ObservationRecord(Base):
    """Append-only sourced observation ledger preserving bi-temporal provenance."""

    __tablename__ = "observations"

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    subject_type: Mapped[str] = mapped_column(String(32), nullable=False)
    subject_id: Mapped[str] = mapped_column(String(128), nullable=False)
    metric: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    value: Mapped[Decimal] = mapped_column(ExactDecimal(38, 18), nullable=False)
    unit: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("data_sources.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    observed_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, index=True)
    received_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, index=True)
    evidence_status: Mapped[str] = mapped_column(
        String(64), nullable=False, default="observed", index=True
    )
    information_kind: Mapped[str] = mapped_column(
        String(64), nullable=False, default="observed_fact", index=True
    )
    supersedes_observation_id: Mapped[str | None] = mapped_column(
        String(128), ForeignKey("observations.id", ondelete="RESTRICT"), nullable=True
    )
    is_test_fixture: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, index=True
    )
    extra_metadata: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSONType, nullable=False, default=dict
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)

    source: Mapped[DataSourceRecord] = relationship("DataSourceRecord", lazy="joined")

    __table_args__ = (
        Index(
            "ix_observations_subject_metric_observed",
            "subject_type",
            "subject_id",
            "metric",
            "observed_at",
        ),
        Index(
            "ix_observations_subject_received",
            "subject_type",
            "subject_id",
            "received_at",
        ),
    )


class EventRecord(Base):
    """Time-indexed global financial, macroeconomic, political, or corporate event."""

    __tablename__ = "events"

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    title: Mapped[str] = mapped_column(String(512), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, index=True)
    recorded_at: Mapped[datetime] = mapped_column(
        UTCDateTime, nullable=False, default=utc_now, index=True
    )
    region: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    severity: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    evidence_status: Mapped[str] = mapped_column(
        String(64), nullable=False, default="observed", index=True
    )
    information_kind: Mapped[str] = mapped_column(
        String(64), nullable=False, default="observed_fact", index=True
    )
    is_test_fixture: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, index=True
    )
    extra_metadata: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSONType, nullable=False, default=dict
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime, nullable=False, default=utc_now, onupdate=utc_now
    )

    source_links: Mapped[list[EventSourceRecord]] = relationship(
        "EventSourceRecord",
        back_populates="event",
        cascade="all, delete-orphan",
        order_by="EventSourceRecord.created_at",
    )
    entity_links: Mapped[list[EventEntityRecord]] = relationship(
        "EventEntityRecord",
        back_populates="event",
        cascade="all, delete-orphan",
        order_by="EventEntityRecord.created_at",
    )


class EventSourceRecord(Base):
    __tablename__ = "event_sources"

    event_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("events.id", ondelete="CASCADE"), primary_key=True
    )
    source_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("data_sources.id", ondelete="RESTRICT"), primary_key=True
    )
    reference_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    cited_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)

    event: Mapped[EventRecord] = relationship("EventRecord", back_populates="source_links")
    source: Mapped[DataSourceRecord] = relationship("DataSourceRecord", lazy="joined")

    __table_args__ = (Index("ix_event_sources_source_id", "source_id"),)


class EventEntityRecord(Base):
    """Links global events to canonical registry entities with explicit epistemic status."""

    __tablename__ = "event_entities"

    event_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("events.id", ondelete="CASCADE"), primary_key=True
    )
    entity_type: Mapped[str] = mapped_column(String(32), primary_key=True)
    entity_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    relationship_type: Mapped[str] = mapped_column(String(64), primary_key=True)
    epistemic_status: Mapped[str] = mapped_column(
        String(64), nullable=False, default="observed_fact"
    )
    confidence: Mapped[Decimal | None] = mapped_column(ExactDecimal(5, 4), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)

    event: Mapped[EventRecord] = relationship("EventRecord", back_populates="entity_links")

    __table_args__ = (Index("ix_event_entities_entity", "entity_type", "entity_id"),)
