"""Deterministic market analytics, cross-venue spreads, and anomaly detection."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from outrun.db.models import (
    AssetRecord,
    InstrumentAssetRecord,
    InstrumentRecord,
    MarketRecord,
    ObservationRecord,
    VenueRecord,
)
from outrun.domain import SubjectType
from outrun.native import native_backend_name, rolling_zscores, spread_bps_batch


@dataclass(slots=True)
class MarketSnapshot:
    market_id: str
    instrument_id: str
    venue_id: str
    venue_name: str
    quote_currency: str
    asset_ids: list[str]
    asset_names: list[str]
    last_price: Decimal | None
    bid_price: Decimal | None
    ask_price: Decimal | None
    open_24h: Decimal | None
    volume_24h: Decimal | None
    pct_change_24h: float | None
    bid_ask_spread_bps: float | None
    observed_at: datetime | None
    source_id: str | None
    observation_id: str | None
    is_stale: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "market_id": self.market_id,
            "instrument_id": self.instrument_id,
            "venue_id": self.venue_id,
            "venue_name": self.venue_name,
            "quote_currency": self.quote_currency,
            "asset_ids": self.asset_ids,
            "asset_names": self.asset_names,
            "last_price": str(self.last_price) if self.last_price is not None else None,
            "bid_price": str(self.bid_price) if self.bid_price is not None else None,
            "ask_price": str(self.ask_price) if self.ask_price is not None else None,
            "open_24h": str(self.open_24h) if self.open_24h is not None else None,
            "volume_24h": str(self.volume_24h) if self.volume_24h is not None else None,
            "pct_change_24h": (
                round(self.pct_change_24h, 4) if self.pct_change_24h is not None else None
            ),
            "bid_ask_spread_bps": (
                round(self.bid_ask_spread_bps, 3) if self.bid_ask_spread_bps is not None else None
            ),
            "observed_at": self.observed_at.isoformat() if self.observed_at else None,
            "source_id": self.source_id,
            "observation_id": self.observation_id,
            "is_stale": self.is_stale,
        }


class MarketAnalyticsEngine:
    """Computes market snapshots, cross-venue spreads, and anomaly signals from observations."""

    def __init__(self, session: Session, *, staleness_seconds: int = 900) -> None:
        self.session = session
        self.staleness_seconds = staleness_seconds

    def compute_market_snapshots(
        self,
        *,
        include_test_fixtures: bool = False,
    ) -> list[MarketSnapshot]:
        markets = (
            self.session.scalars(
                select(MarketRecord).options(
                    selectinload(MarketRecord.venue),
                    selectinload(MarketRecord.instrument)
                    .selectinload(InstrumentRecord.asset_links)
                    .selectinload(InstrumentAssetRecord.asset),
                )
            )
            .unique()
            .all()
        )
        if not markets:
            return []

        obs_stmt = (
            select(ObservationRecord)
            .where(ObservationRecord.subject_type == SubjectType.MARKET.value)
            .order_by(ObservationRecord.observed_at.desc(), ObservationRecord.received_at.desc())
        )
        if not include_test_fixtures:
            obs_stmt = obs_stmt.where(ObservationRecord.is_test_fixture.is_(False))

        latest_by_market_metric: dict[tuple[str, str], ObservationRecord] = {}
        for obs in self.session.scalars(obs_stmt).all():
            key = (obs.subject_id, obs.metric)
            if key not in latest_by_market_metric:
                latest_by_market_metric[key] = obs

        now = datetime.now(timezone.utc)
        snapshots: list[MarketSnapshot] = []
        bid_indices: list[int] = []
        bids: list[float] = []
        asks: list[float] = []

        for market in markets:
            last_obs = (
                latest_by_market_metric.get((market.id, "last_price"))
                or latest_by_market_metric.get((market.id, "fx_reference_rate"))
                or latest_by_market_metric.get((market.id, "reference_price"))
            )
            if last_obs is None:
                continue

            bid_obs = latest_by_market_metric.get((market.id, "bid_price"))
            ask_obs = latest_by_market_metric.get((market.id, "ask_price"))
            open_obs = latest_by_market_metric.get(
                (market.id, "open_24h")
            ) or latest_by_market_metric.get((market.id, "prev_close"))
            vol_obs = latest_by_market_metric.get((market.id, "volume_24h"))

            pct_change: float | None = None
            if open_obs is not None and open_obs.value > 0:
                pct_change = float((last_obs.value - open_obs.value) / open_obs.value) * 100.0

            age_s = max(0.0, (now - last_obs.observed_at).total_seconds())
            asset_ids = [link.asset_id for link in market.instrument.asset_links]
            asset_names = [
                link.asset.name for link in market.instrument.asset_links if link.asset is not None
            ]
            venue_name = (
                market.venue.name if isinstance(market.venue, VenueRecord) else market.venue_id
            )

            snap = MarketSnapshot(
                market_id=market.id,
                instrument_id=market.instrument_id,
                venue_id=market.venue_id,
                venue_name=venue_name,
                quote_currency=market.quote_currency,
                asset_ids=asset_ids,
                asset_names=asset_names,
                last_price=last_obs.value,
                bid_price=bid_obs.value if bid_obs else None,
                ask_price=ask_obs.value if ask_obs else None,
                open_24h=open_obs.value if open_obs else None,
                volume_24h=vol_obs.value if vol_obs else None,
                pct_change_24h=pct_change,
                bid_ask_spread_bps=None,
                observed_at=last_obs.observed_at,
                source_id=last_obs.source_id,
                observation_id=last_obs.id,
                is_stale=age_s > float(self.staleness_seconds),
            )
            if bid_obs is not None and ask_obs is not None:
                bid_indices.append(len(snapshots))
                bids.append(float(bid_obs.value))
                asks.append(float(ask_obs.value))
            snapshots.append(snap)

        if bids:
            computed = spread_bps_batch(bids, asks)
            for idx, spread_val in zip(bid_indices, computed, strict=False):
                snapshots[idx].bid_ask_spread_bps = spread_val

        return snapshots

    def compute_cross_venue_spreads(
        self,
        *,
        include_test_fixtures: bool = False,
    ) -> list[dict[str, Any]]:
        """Detect price discrepancies for the same instrument + quote currency across venues."""

        snapshots = self.compute_market_snapshots(include_test_fixtures=include_test_fixtures)
        grouped: dict[tuple[str, str], list[MarketSnapshot]] = {}
        for snap in snapshots:
            if snap.last_price is None:
                continue
            grouped.setdefault((snap.instrument_id, snap.quote_currency), []).append(snap)

        spreads: list[dict[str, Any]] = []
        low_prices: list[float] = []
        high_prices: list[float] = []
        meta_rows: list[dict[str, Any]] = []

        for (instrument_id, quote_currency), items in grouped.items():
            if len(items) < 2:
                continue
            ordered = sorted(items, key=lambda s: s.last_price or Decimal("0"))
            low = ordered[0]
            high = ordered[-1]
            assert low.last_price is not None and high.last_price is not None
            low_prices.append(float(low.last_price))
            high_prices.append(float(high.last_price))
            meta_rows.append(
                {
                    "instrument_id": instrument_id,
                    "asset_ids": low.asset_ids,
                    "asset_names": low.asset_names,
                    "quote_currency": quote_currency,
                    "low_venue": low.venue_id,
                    "low_market_id": low.market_id,
                    "low_price": str(low.last_price),
                    "low_source_id": low.source_id,
                    "high_venue": high.venue_id,
                    "high_market_id": high.market_id,
                    "high_price": str(high.last_price),
                    "high_source_id": high.source_id,
                    "price_diff": str(high.last_price - low.last_price),
                }
            )

        if low_prices:
            bps_vals = spread_bps_batch(low_prices, high_prices)
            for row, bps in zip(meta_rows, bps_vals, strict=False):
                row["spread_bps"] = round(bps, 3)
                spreads.append(row)

        spreads.sort(key=lambda item: item["spread_bps"], reverse=True)
        return spreads

    def detect_unusual_activity(
        self,
        *,
        pct_move_threshold: float = 1.5,
        zscore_threshold: float = 2.0,
        include_test_fixtures: bool = False,
    ) -> dict[str, Any]:
        """Identify markets with elevated 24h moves, rolling z-scores, or cross-venue spreads."""

        snapshots = self.compute_market_snapshots(include_test_fixtures=include_test_fixtures)
        spreads = self.compute_cross_venue_spreads(include_test_fixtures=include_test_fixtures)
        findings: list[dict[str, Any]] = []

        for snap in snapshots:
            series_stmt = (
                select(ObservationRecord.value)
                .where(
                    ObservationRecord.subject_type == SubjectType.MARKET.value,
                    ObservationRecord.subject_id == snap.market_id,
                    ObservationRecord.metric.in_(("last_price", "fx_reference_rate")),
                )
                .order_by(ObservationRecord.observed_at.asc())
            )
            if not include_test_fixtures:
                series_stmt = series_stmt.where(ObservationRecord.is_test_fixture.is_(False))
            series = [float(v) for v in self.session.scalars(series_stmt).all()]
            latest_z = 0.0
            if len(series) >= 5:
                zscores = rolling_zscores(series, min(20, len(series)))
                latest_z = zscores[-1]

            abs_move = abs(snap.pct_change_24h) if snap.pct_change_24h is not None else 0.0
            signals: list[str] = []
            if snap.pct_change_24h is not None and abs_move >= pct_move_threshold:
                direction = "up" if snap.pct_change_24h > 0 else "down"
                signals.append(f"24h move {direction} {abs_move:.2f}% from open")
            if abs(latest_z) >= zscore_threshold:
                signals.append(f"rolling z-score {latest_z:.2f} across {len(series)} observations")

            if signals:
                findings.append(
                    {
                        "market_id": snap.market_id,
                        "asset_ids": snap.asset_ids,
                        "asset_names": snap.asset_names,
                        "venue_id": snap.venue_id,
                        "last_price": str(snap.last_price) if snap.last_price is not None else None,
                        "pct_change_24h": (
                            round(snap.pct_change_24h, 4)
                            if snap.pct_change_24h is not None
                            else None
                        ),
                        "rolling_zscore": round(latest_z, 3),
                        "signals": signals,
                        "source_id": snap.source_id,
                        "observation_id": snap.observation_id,
                        "observed_at": snap.observed_at.isoformat() if snap.observed_at else None,
                        "epistemic_status": "observed_fact",
                    }
                )

        # Also include latest non-market asset observations (e.g., Treasury yields) for context.
        asset_obs_stmt = (
            select(ObservationRecord, AssetRecord.name)
            .join(AssetRecord, AssetRecord.id == ObservationRecord.subject_id)
            .where(ObservationRecord.subject_type == SubjectType.ASSET.value)
            .order_by(ObservationRecord.observed_at.desc())
        )
        if not include_test_fixtures:
            asset_obs_stmt = asset_obs_stmt.where(ObservationRecord.is_test_fixture.is_(False))

        macro_latest: dict[str, dict[str, Any]] = {}
        for obs, asset_name in self.session.execute(asset_obs_stmt).all():
            if obs.subject_id not in macro_latest:
                macro_latest[obs.subject_id] = {
                    "asset_id": obs.subject_id,
                    "asset_name": asset_name,
                    "metric": obs.metric,
                    "value": str(obs.value),
                    "unit": obs.unit,
                    "source_id": obs.source_id,
                    "observation_id": obs.id,
                    "observed_at": obs.observed_at.isoformat(),
                }

        findings.sort(
            key=lambda item: max(
                abs(item["pct_change_24h"] or 0.0), abs(item["rolling_zscore"] or 0.0)
            ),
            reverse=True,
        )
        return {
            "native_backend": native_backend_name(),
            "markets_evaluated": len(snapshots),
            "unusual_activity": findings,
            "cross_venue_spreads": spreads,
            "macro_benchmarks": list(macro_latest.values()),
        }
