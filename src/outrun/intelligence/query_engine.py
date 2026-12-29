"""Model-agnostic natural-language intelligence query & orchestration engine.

Retrieves real verified observations, events, spreads, anomalies, and event
transmission hypotheses from Outrun's knowledge store and synthesizes a
structured, source-cited response that explicitly separates:
- verified_facts (sourced observations and events)
- analysis / hypotheses (computed metrics and transmission pathways)
- uncertainties (missing feeds, stale observations, non-causality caveats)

A pluggable `AnswerSynthesizer` protocol keeps the retrieval and data layers
independent of any particular LLM provider.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Protocol
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from outrun.db.models import (
    AssetRecord,
    EventEntityRecord,
    EventRecord,
    EventSourceRecord,
    IngestionJobRecord,
    InstrumentAssetRecord,
    InstrumentRecord,
    IntelligenceAnalysisRecord,
    MarketRecord,
    ObservationRecord,
    utc_now,
)
from outrun.domain import InformationKind, SubjectType

from .analytics import MarketAnalyticsEngine
from .event_pipeline import EventIntelligencePipeline


@dataclass(slots=True)
class QueryEvidenceBundle:
    question: str
    intent: str
    subject_type: str | None
    subject_id: str | None
    verified_facts: list[dict[str, Any]]
    hypotheses: list[dict[str, Any]]
    uncertainties: list[str]
    source_ids: list[str]
    reasoning_trace: dict[str, Any]


class AnswerSynthesizer(Protocol):
    """Provider-agnostic interface for turning retrieved evidence into a readable answer."""

    def synthesize(self, bundle: QueryEvidenceBundle) -> str: ...


class DeterministicEvidenceSynthesizer:
    """Zero-hallucination deterministic synthesizer grounded strictly in retrieved evidence."""

    def synthesize(self, bundle: QueryEvidenceBundle) -> str:
        parts: list[str] = []
        if bundle.verified_facts:
            parts.append(
                f"Retrieved {len(bundle.verified_facts)} verified fact(s) from "
                f"{len(bundle.source_ids)} source(s)."
            )
            for fact in bundle.verified_facts[:5]:
                if "headline" in fact:
                    parts.append(fact["headline"])
        else:
            parts.append(
                "No live verified market observations were found in Outrun's registry "
                "for this query."
            )

        if bundle.hypotheses:
            parts.append(
                f"Analytical hypotheses ({len(bundle.hypotheses)}): "
                + "; ".join(
                    h.get("summary") or h.get("transmission_mechanism", "")
                    for h in bundle.hypotheses[:3]
                )
            )

        if bundle.uncertainties:
            parts.append("Data gaps & caveats: " + " ".join(bundle.uncertainties[:2]))

        return " ".join(parts)


# Aliases that help resolve natural-language queries to canonical asset IDs.
ENTITY_ALIASES: dict[str, str] = {
    "nvidia": "asset:nvidia",
    "nvda": "asset:nvidia",
    "apple": "asset:apple",
    "aapl": "asset:apple",
    "microsoft": "asset:microsoft",
    "msft": "asset:microsoft",
    "gold": "asset:gold",
    "xau": "asset:gold",
    "paxg": "asset:gold",
    "bitcoin": "asset:btc",
    "btc": "asset:btc",
    "ethereum": "asset:eth",
    "eth": "asset:eth",
    "solana": "asset:sol",
    "sol": "asset:sol",
    "euro": "asset:eur",
    "eur": "asset:eur",
    "eur/usd": "asset:eur",
    "eurusd": "asset:eur",
    "dollar": "asset:usd",
    "usd": "asset:usd",
    "treasury": "asset:us-treasury-notes",
    "treasuries": "asset:us-treasury-notes",
    "bond": "asset:us-treasury-bonds",
    "bonds": "asset:us-treasury-bonds",
    "oil": "asset:wti-crude",
    "wti": "asset:wti-crude",
    "jpmorgan": "asset:jpmorgan",
    "exxon": "asset:exxonmobil",
    "tsmc": "asset:tsmc",
}


class IntelligenceQueryEngine:
    """Orchestrates natural-language financial intelligence retrieval and traceable synthesis."""

    def __init__(
        self,
        session: Session,
        *,
        synthesizer: AnswerSynthesizer | None = None,
    ) -> None:
        self.session = session
        self.analytics = MarketAnalyticsEngine(session)
        self.event_pipeline = EventIntelligencePipeline(session)
        self.synthesizer = synthesizer or DeterministicEvidenceSynthesizer()

    def _detect_asset(self, question: str) -> AssetRecord | None:
        q_lower = question.lower()
        for alias, asset_id in ENTITY_ALIASES.items():
            if alias in q_lower:
                found = self.session.get(AssetRecord, asset_id)
                if found is not None:
                    return found
        # Fallback: scan registered assets for name/ID mention
        for asset in self.session.scalars(select(AssetRecord)).all():
            if len(asset.name) >= 3 and asset.name.lower() in q_lower:
                return asset
            if asset.id.lower() in q_lower:
                return asset
        return None

    def _detect_event(self, question: str, event_id: str | None = None) -> EventRecord | None:
        if event_id:
            return self.session.get(EventRecord, event_id)
        for token in question.replace(",", " ").replace("?", " ").split():
            if token.startswith("event:"):
                found = self.session.get(EventRecord, token)
                if found is not None:
                    return found
        return None

    def _check_missing_credential_sources(self) -> list[str]:
        jobs = self.session.scalars(
            select(IngestionJobRecord).where(
                IngestionJobRecord.requires_credentials.is_(True),
                IngestionJobRecord.credentials_configured.is_(False),
            )
        ).all()
        return [f"{j.source_id} ({j.adapter_name})" for j in jobs]

    def answer(
        self,
        question: str,
        *,
        event_id: str | None = None,
        persist: bool = True,
    ) -> dict[str, Any]:
        """Execute retrieval and analysis for a natural-language financial question."""

        q_clean = question.strip()
        q_lower = q_clean.lower()

        explicit_event = self._detect_event(q_clean, event_id=event_id)
        matched_asset = self._detect_asset(q_clean)

        if explicit_event is not None or (
            any(kw in q_lower for kw in ("event", "fed", "ecb", "announcement", "rate decision"))
            and any(kw in q_lower for kw in ("affect", "impact", "mean", "consequence", "could"))
        ):
            bundle = self._handle_event_impact_query(q_clean, explicit_event)
        elif any(
            kw in q_lower
            for kw in ("unusual", "anomal", "mover", "spread", "arbitrage", "volatile")
        ):
            bundle = self._handle_unusual_activity_query(q_clean)
        elif matched_asset is not None:
            bundle = self._handle_asset_query(q_clean, matched_asset)
        else:
            bundle = self._handle_global_markets_query(q_clean)

        answer_text = self.synthesizer.synthesize(bundle)
        analysis_id = f"analysis:{uuid4().hex[:14]}"
        now = utc_now()

        if persist:
            self.session.add(
                IntelligenceAnalysisRecord(
                    id=analysis_id,
                    analysis_type="nl_query",
                    subject_type=bundle.subject_type,
                    subject_id=bundle.subject_id,
                    trigger_event_id=(
                        bundle.subject_id
                        if bundle.subject_type == SubjectType.EVENT.value
                        else None
                    ),
                    question=q_clean,
                    summary=answer_text,
                    epistemic_status=InformationKind.ANALYTICAL_CONCLUSION.value,
                    confidence=Decimal("0.7000") if bundle.verified_facts else Decimal("0.3000"),
                    verified_facts=bundle.verified_facts,
                    hypotheses=bundle.hypotheses,
                    uncertainties=bundle.uncertainties,
                    source_ids=bundle.source_ids,
                    reasoning_trace=bundle.reasoning_trace,
                    created_at=now,
                )
            )
            self.session.commit()

        return {
            "analysis_id": analysis_id,
            "question": q_clean,
            "intent": bundle.intent,
            "answer": answer_text,
            "subject_type": bundle.subject_type,
            "subject_id": bundle.subject_id,
            "verified_facts": bundle.verified_facts,
            "hypotheses": bundle.hypotheses,
            "uncertainties": bundle.uncertainties,
            "sources": bundle.source_ids,
            "reasoning_trace": bundle.reasoning_trace,
            "generated_at": now.isoformat(),
        }

    def _handle_asset_query(self, question: str, asset: AssetRecord) -> QueryEvidenceBundle:
        facts: list[dict[str, Any]] = []
        hypotheses: list[dict[str, Any]] = []
        uncertainties: list[str] = []
        sources: set[str] = set()

        # Find linked instruments and markets for this canonical asset.
        instruments = (
            self.session.scalars(
                select(InstrumentRecord)
                .join(InstrumentAssetRecord)
                .where(InstrumentAssetRecord.asset_id == asset.id)
            )
            .unique()
            .all()
        )
        instrument_ids = [i.id for i in instruments]
        markets = (
            self.session.scalars(
                select(MarketRecord).where(MarketRecord.instrument_id.in_(instrument_ids))
            ).all()
            if instrument_ids
            else []
        )
        market_ids = [m.id for m in markets]

        # Retrieve market snapshots for this asset's markets (live non-fixture data).
        all_snapshots = self.analytics.compute_market_snapshots(include_test_fixtures=False)
        asset_snapshots = [s for s in all_snapshots if asset.id in s.asset_ids]

        for snap in asset_snapshots:
            if snap.source_id:
                sources.add(snap.source_id)
            move_part = (
                f" ({snap.pct_change_24h:+.2f}% vs 24h open)"
                if snap.pct_change_24h is not None
                else ""
            )
            spread_part = (
                f", bid-ask spread {snap.bid_ask_spread_bps:.2f} bps"
                if snap.bid_ask_spread_bps is not None
                else ""
            )
            facts.append(
                {
                    "kind": "market_observation",
                    "headline": (
                        f"{asset.name} on {snap.venue_name} ({snap.market_id}): "
                        f"{snap.last_price} {snap.quote_currency}{move_part}{spread_part} "
                        f"[source: {snap.source_id}]."
                    ),
                    **snap.to_dict(),
                }
            )

        # Direct asset-level observations (e.g., Treasury yields, macro indicators)
        asset_obs = self.session.scalars(
            select(ObservationRecord)
            .where(
                ObservationRecord.subject_type == SubjectType.ASSET.value,
                ObservationRecord.subject_id == asset.id,
                ObservationRecord.is_test_fixture.is_(False),
            )
            .order_by(ObservationRecord.observed_at.desc())
            .limit(5)
        ).all()
        for obs in asset_obs:
            sources.add(obs.source_id)
            facts.append(
                {
                    "kind": "asset_observation",
                    "headline": (
                        f"{asset.name} {obs.metric}: {obs.value} {obs.unit or ''} "
                        f"(observed {obs.observed_at.date().isoformat()}, source: {obs.source_id})."
                    ),
                    "observation_id": obs.id,
                    "metric": obs.metric,
                    "value": str(obs.value),
                    "unit": obs.unit,
                    "observed_at": obs.observed_at.isoformat(),
                    "source_id": obs.source_id,
                    "evidence_status": obs.evidence_status,
                }
            )

        # Cross-venue spreads if multiple venues trade this asset
        for spread in self.analytics.compute_cross_venue_spreads(include_test_fixtures=False):
            if asset.id in spread["asset_ids"]:
                hypotheses.append(
                    {
                        "kind": "cross_venue_spread",
                        "epistemic_status": InformationKind.OBSERVED_FACT.value,
                        "summary": (
                            f"Cross-venue spread of {spread['spread_bps']} bps between "
                            f"{spread['low_venue']} ({spread['low_price']}) and "
                            f"{spread['high_venue']} ({spread['high_price']})."
                        ),
                        **spread,
                    }
                )

        # Linked recent global events
        event_ids = set(
            self.session.scalars(
                select(EventEntityRecord.event_id).where(
                    EventEntityRecord.entity_type == "asset",
                    EventEntityRecord.entity_id == asset.id,
                )
            ).all()
        )
        if market_ids:
            event_ids.update(
                self.session.scalars(
                    select(EventEntityRecord.event_id).where(
                        EventEntityRecord.entity_type == "market",
                        EventEntityRecord.entity_id.in_(market_ids),
                    )
                ).all()
            )

        if event_ids:
            events = (
                self.session.scalars(
                    select(EventRecord)
                    .options(
                        selectinload(EventRecord.source_links),
                        selectinload(EventRecord.entity_links),
                    )
                    .where(EventRecord.id.in_(event_ids))
                    .order_by(EventRecord.occurred_at.desc())
                    .limit(5)
                )
                .unique()
                .all()
            )
            for ev in events:
                for sl in ev.source_links:
                    sources.add(sl.source_id)
                facts.append(
                    {
                        "kind": "related_event",
                        "headline": (
                            f"Recent {ev.category} event ({ev.occurred_at.date().isoformat()}): "
                            f"{ev.title}."
                        ),
                        "event_id": ev.id,
                        "title": ev.title,
                        "category": ev.category,
                        "occurred_at": ev.occurred_at.isoformat(),
                    }
                )
                for link in ev.entity_links:
                    if link.entity_id == asset.id or link.entity_id in market_ids:
                        hypotheses.append(
                            {
                                "kind": "event_transmission_hypothesis",
                                "event_id": ev.id,
                                "relationship_type": link.relationship_type,
                                "epistemic_status": link.epistemic_status,
                                "confidence": (
                                    str(link.confidence) if link.confidence is not None else None
                                ),
                                "summary": link.notes or f"Linked via {link.relationship_type}.",
                            }
                        )

        # Honest uncertainty reporting when live market data is unavailable
        if not asset_snapshots and not asset_obs:
            missing_creds = self._check_missing_credential_sources()
            if asset.asset_class == "equity":
                uncertainties.append(
                    f"No live equity price observations are currently stored for {asset.name} "
                    f"({asset.id}). Canonical issuer/instrument metadata is present, but live "
                    "U.S. equity tick quotes require configuring OUTRUN_FINNHUB_API_KEY "
                    "(or another licensed equities adapter)."
                )
            else:
                uncertainties.append(
                    f"No live observations have been ingested yet for {asset.name} ({asset.id})."
                )
            if missing_creds:
                uncertainties.append(
                    f"Credential-gated providers not yet configured: {', '.join(missing_creds)}."
                )
        elif asset.id == "asset:gold":
            uncertainties.append(
                "Gold spot pricing currently reflects PAXG (Paxos Gold tokenized gold on Kraken), "
                "which is backed by physical gold custody claims and may trade at a small basis "
                "spread relative to London LBMA spot bullion."
            )

        uncertainties.append(
            "Linked macro/central-bank events represent contextual hypotheses rather than "
            "proven single-factor causation."
        )

        return QueryEvidenceBundle(
            question=question,
            intent="asset_intelligence",
            subject_type=SubjectType.ASSET.value,
            subject_id=asset.id,
            verified_facts=facts,
            hypotheses=hypotheses,
            uncertainties=uncertainties,
            source_ids=sorted(sources),
            reasoning_trace={
                "resolved_asset": asset.id,
                "instruments_checked": instrument_ids,
                "markets_checked": market_ids,
                "live_snapshots_found": len(asset_snapshots),
                "asset_observations_found": len(asset_obs),
                "linked_events_found": len(event_ids),
            },
        )

    def _handle_event_impact_query(
        self, question: str, explicit_event: EventRecord | None
    ) -> QueryEvidenceBundle:
        target = explicit_event
        if target is None:
            target = self.session.scalar(
                select(EventRecord)
                .where(EventRecord.is_test_fixture.is_(False))
                .order_by(EventRecord.occurred_at.desc())
            )
        if target is None:
            target = self.session.scalar(
                select(EventRecord).order_by(EventRecord.occurred_at.desc())
            )
        if target is None:
            return QueryEvidenceBundle(
                question=question,
                intent="event_impact",
                subject_type=None,
                subject_id=None,
                verified_facts=[],
                hypotheses=[],
                uncertainties=[
                    "No global events have been ingested yet. Run the Federal Reserve or ECB "
                    "RSS ingestion jobs to populate official events."
                ],
                source_ids=[],
                reasoning_trace={"event_found": False},
            )

        result = self.event_pipeline.process_event(target.id)
        facts = [
            {
                "kind": "event",
                "headline": (
                    f"Event '{target.title}' ({target.category}, "
                    f"{target.occurred_at.date().isoformat()}): {target.summary[:220]}"
                ),
                **result["verified_facts"][0],
            },
            *result["verified_facts"][1:],
        ]
        return QueryEvidenceBundle(
            question=question,
            intent="event_impact",
            subject_type=SubjectType.EVENT.value,
            subject_id=target.id,
            verified_facts=facts,
            hypotheses=result["hypotheses"],
            uncertainties=result["uncertainties"],
            source_ids=result["source_ids"],
            reasoning_trace={
                "event_id": target.id,
                "pipeline_analysis_id": result["analysis_id"],
                "reactions_measured": len(result["measured_reactions"]),
            },
        )

    def _handle_unusual_activity_query(self, question: str) -> QueryEvidenceBundle:
        report = self.analytics.detect_unusual_activity(include_test_fixtures=False)
        facts: list[dict[str, Any]] = []
        hypotheses: list[dict[str, Any]] = []
        sources: set[str] = set()

        for item in report["unusual_activity"]:
            if item.get("source_id"):
                sources.add(item["source_id"])
            names = ", ".join(item["asset_names"]) or item["market_id"]
            facts.append(
                {
                    "kind": "unusual_activity",
                    "headline": (
                        f"{names} ({item['market_id']}): price {item['last_price']} — "
                        f"{'; '.join(item['signals'])} [source: {item['source_id']}]."
                    ),
                    **item,
                }
            )

        for spread in report["cross_venue_spreads"]:
            if spread.get("low_source_id"):
                sources.add(spread["low_source_id"])
            if spread.get("high_source_id"):
                sources.add(spread["high_source_id"])
            hypotheses.append(
                {
                    "kind": "cross_venue_spread",
                    "epistemic_status": InformationKind.OBSERVED_FACT.value,
                    "summary": (
                        f"Cross-venue spread on {spread['instrument_id']}: "
                        f"{spread['spread_bps']} bps ({spread['low_venue']} {spread['low_price']} "
                        f"vs {spread['high_venue']} {spread['high_price']})."
                    ),
                    **spread,
                }
            )

        uncertainties: list[str] = []
        if not facts:
            uncertainties.append(
                f"Evaluated {report['markets_evaluated']} live market(s); none currently exceed "
                "the unusual-activity thresholds (|24h move| >= 1.5% or |z-score| >= 2.0)."
            )
        missing_creds = self._check_missing_credential_sources()
        if missing_creds:
            uncertainties.append(
                f"Equities/FRED coverage requires optional credentials: {', '.join(missing_creds)}."
            )

        return QueryEvidenceBundle(
            question=question,
            intent="unusual_activity",
            subject_type=None,
            subject_id=None,
            verified_facts=facts,
            hypotheses=hypotheses,
            uncertainties=uncertainties,
            source_ids=sorted(sources),
            reasoning_trace={
                "native_backend": report["native_backend"],
                "markets_evaluated": report["markets_evaluated"],
                "anomalies_found": len(facts),
                "cross_venue_spreads_found": len(hypotheses),
            },
        )

    def _handle_global_markets_query(self, question: str) -> QueryEvidenceBundle:
        snapshots = self.analytics.compute_market_snapshots(include_test_fixtures=False)
        report = self.analytics.detect_unusual_activity(include_test_fixtures=False)
        recent_events = (
            self.session.scalars(
                select(EventRecord)
                .options(
                    selectinload(EventRecord.source_links).selectinload(EventSourceRecord.source)
                )
                .where(EventRecord.is_test_fixture.is_(False))
                .order_by(EventRecord.occurred_at.desc())
                .limit(5)
            )
            .unique()
            .all()
        )

        facts: list[dict[str, Any]] = []
        hypotheses: list[dict[str, Any]] = []
        sources: set[str] = set()

        for snap in snapshots[:8]:
            if snap.source_id:
                sources.add(snap.source_id)
            move_str = (
                f" ({snap.pct_change_24h:+.2f}% 24h)" if snap.pct_change_24h is not None else ""
            )
            label = ", ".join(snap.asset_names) or snap.market_id
            facts.append(
                {
                    "kind": "market_snapshot",
                    "headline": (
                        f"{label} on {snap.venue_name}: {snap.last_price} "
                        f"{snap.quote_currency}{move_str} [source: {snap.source_id}]."
                    ),
                    **snap.to_dict(),
                }
            )

        for macro in report["macro_benchmarks"][:4]:
            sources.add(macro["source_id"])
            facts.append(
                {
                    "kind": "macro_benchmark",
                    "headline": (
                        f"{macro['asset_name']} {macro['metric']}: {macro['value']} "
                        f"{macro['unit'] or ''} [source: {macro['source_id']}]."
                    ),
                    **macro,
                }
            )

        for ev in recent_events:
            for sl in ev.source_links:
                sources.add(sl.source_id)
            facts.append(
                {
                    "kind": "recent_event",
                    "headline": (
                        f"Official {ev.category} release ({ev.occurred_at.date().isoformat()}): "
                        f"{ev.title}."
                    ),
                    "event_id": ev.id,
                    "title": ev.title,
                    "category": ev.category,
                    "occurred_at": ev.occurred_at.isoformat(),
                }
            )

        for spread in report["cross_venue_spreads"][:3]:
            hypotheses.append(
                {
                    "kind": "cross_venue_spread",
                    "epistemic_status": InformationKind.OBSERVED_FACT.value,
                    "summary": (
                        f"{spread['instrument_id']} venue spread: {spread['spread_bps']} bps "
                        f"({spread['low_venue']} vs {spread['high_venue']})."
                    ),
                    **spread,
                }
            )

        uncertainties: list[str] = []
        missing_creds = self._check_missing_credential_sources()
        if missing_creds:
            uncertainties.append(
                "Global overview currently reflects live credential-free sources (Kraken, "
                "Coinbase, ECB FX, U.S. Treasury, Fed/ECB press feeds); additional equities/FRED "
                f"series activate once configured: {', '.join(missing_creds)}."
            )
        if not facts:
            uncertainties.append(
                "No live observations or events have been ingested yet. Wait for the autonomous "
                "worker bootstrap cycle or trigger an ingestion job."
            )

        return QueryEvidenceBundle(
            question=question,
            intent="global_markets_overview",
            subject_type=None,
            subject_id=None,
            verified_facts=facts,
            hypotheses=hypotheses,
            uncertainties=uncertainties,
            source_ids=sorted(sources),
            reasoning_trace={
                "market_snapshots": len(snapshots),
                "macro_benchmarks": len(report["macro_benchmarks"]),
                "recent_events": len(recent_events),
                "native_backend": report["native_backend"],
            },
        )
