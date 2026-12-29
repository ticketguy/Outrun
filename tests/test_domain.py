from datetime import datetime, timezone
from decimal import Decimal

import pytest

from outrun import (
    Asset,
    AssetClass,
    Event,
    Instrument,
    InstrumentKind,
    Market,
    Observation,
    Venue,
)


def test_asset_and_instrument_are_distinct_entities():
    asset = Asset("asset:nvidia", "NVIDIA", AssetClass.EQUITY)
    instrument = Instrument(
        "instrument:nvda:nasdaq:equity",
        "NVIDIA common stock",
        InstrumentKind.EQUITY,
        (asset.id,),
        symbol="NVDA",
    )

    assert instrument.asset_ids == (asset.id,)
    assert instrument.id != asset.id


def test_instrument_requires_an_underlying_asset():
    with pytest.raises(ValueError, match="at least one asset"):
        Instrument("instrument:orphan", "Orphan", InstrumentKind.OTHER, ())


def test_instrument_rejects_duplicate_asset_relationships():
    with pytest.raises(ValueError, match="must be unique"):
        Instrument(
            "instrument:bundle",
            "Bundle",
            InstrumentKind.ETF,
            ("asset:one", "asset:one"),
        )


def test_market_connects_instrument_and_venue():
    market = Market(
        "market:nvda:nasdaq",
        "instrument:nvda:nasdaq:equity",
        "venue:nasdaq",
        "USD",
    )

    assert market.venue_id == "venue:nasdaq"
    assert market.instrument_id == "instrument:nvda:nasdaq:equity"


def test_observation_normalizes_timestamps_to_utc():
    observation = Observation(
        id="observation:1",
        subject_id="asset:nvidia",
        metric="reference_price",
        value=Decimal("145.25"),
        source_id="source:example",
        observed_at=datetime(2026, 1, 1, 12, tzinfo=timezone.utc),
        received_at=datetime(2026, 1, 1, 12, 0, 1, tzinfo=timezone.utc),
        unit="USD",
    )

    assert observation.value == Decimal("145.25")
    assert observation.observed_at.tzinfo == timezone.utc


def test_observation_rejects_naive_timestamps():
    with pytest.raises(ValueError, match="timezone-aware"):
        Observation(
            id="observation:bad",
            subject_id="asset:nvidia",
            metric="reference_price",
            value=Decimal("145.25"),
            source_id="source:example",
            observed_at=datetime(2026, 1, 1, 12),
            received_at=datetime(2026, 1, 1, 12, 0, 1, tzinfo=timezone.utc),
        )


def test_event_requires_sources_and_timezone_aware_time():
    event = Event(
        id="event:fed-rate-decision",
        title="Central bank rate decision",
        category="monetary_policy",
        occurred_at=datetime(2026, 1, 1, 18, tzinfo=timezone.utc),
        summary="A policy rate decision was announced.",
        source_ids=("source:central-bank",),
    )

    assert event.source_ids == ("source:central-bank",)

    with pytest.raises(ValueError, match="at least one source"):
        Event(
            id="event:unsourced",
            title="Unverified event",
            category="other",
            occurred_at=datetime(2026, 1, 1, 18, tzinfo=timezone.utc),
            summary="No source attached.",
            source_ids=(),
        )


def test_venue_requires_identity():
    with pytest.raises(ValueError, match="venue id"):
        Venue("", "NASDAQ", "exchange")
