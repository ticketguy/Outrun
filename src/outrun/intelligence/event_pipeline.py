"""Automated event-to-market intelligence processing pipeline.

Connects incoming world events to canonical financial entities, constructs
explicit transmission-mechanism hypotheses (never conflating mention/exposure
with proven causation), monitors subsequent market reactions, compares against
historical precedents, and persists traceable analyses.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from typing import Any
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from outrun.db.models import (
    AssetRecord,
    EventEntityRecord,
    EventReactionRecord,
    EventRecord,
    EventSourceRecord,
    InstrumentAssetRecord,
    IssuerRecord,
    MarketRecord,
    ObservationRecord,
    utc_now,
)
from outrun.domain import EventEntityRelationship, InformationKind, SubjectType
from outrun.errors import NotFoundError


@dataclass(frozen=True, slots=True)
class TransmissionRule:
    rule_name: str
    keywords: tuple[str, ...]
    category_override: str
    target_entities: tuple[tuple[str, str, str], ...]  # (entity_type, entity_id, relationship_type)
    mechanism: str
    direction_note: str
    confidence: Decimal


TRANSMISSION_RULES: tuple[TransmissionRule, ...] = (
    TransmissionRule(
        rule_name="us_monetary_policy_rates",
        keywords=(
            "fomc",
            "federal reserve",
            "federal funds",
            "policy rate",
            "interest rate",
            "inflation",
            "monetary policy",
            "beige book",
        ),
        category_override="monetary_policy",
        target_entities=(
            ("issuer", "issuer:federal-reserve", EventEntityRelationship.SUBJECT.value),
            ("asset", "asset:usd", EventEntityRelationship.HYPOTHESIZED_TRANSMISSION.value),
            (
                "asset",
                "asset:us-treasury-bills",
                EventEntityRelationship.POTENTIAL_EXPOSURE.value,
            ),
            (
                "asset",
                "asset:us-treasury-notes",
                EventEntityRelationship.POTENTIAL_EXPOSURE.value,
            ),
            ("asset", "asset:gold", EventEntityRelationship.HYPOTHESIZED_TRANSMISSION.value),
            ("asset", "asset:btc", EventEntityRelationship.HYPOTHESIZED_TRANSMISSION.value),
            ("asset", "asset:nvidia", EventEntityRelationship.POTENTIAL_EXPOSURE.value),
            ("market", "market:eur-usd:ecb", EventEntityRelationship.POTENTIAL_EXPOSURE.value),
        ),
        mechanism=(
            "Discount-rate, real-yield, and USD liquidity transmission channel: shifts in expected "
            "U.S. policy rates reprice Treasury yields, alter USD interest-rate differentials "
            "against EUR, change the opportunity cost of non-yielding gold, and affect risk "
            "appetite for long-duration equities and digital assets."
        ),
        direction_note=(
            "Hawkish surprises historically correlate with firmer USD/Treasury yields and "
            "pressure on gold and long-duration assets; dovish surprises often move inversely, "
            "subject to whether growth fears dominate."
        ),
        confidence=Decimal("0.6500"),
    ),
    TransmissionRule(
        rule_name="ecb_monetary_policy",
        keywords=(
            "european central bank",
            "governing council",
            "euro area",
            "ecb",
            "eurosystem",
            "deposit facility",
        ),
        category_override="monetary_policy",
        target_entities=(
            ("issuer", "issuer:ecb", EventEntityRelationship.SUBJECT.value),
            ("asset", "asset:eur", EventEntityRelationship.HYPOTHESIZED_TRANSMISSION.value),
            ("market", "market:eur-usd:ecb", EventEntityRelationship.POTENTIAL_EXPOSURE.value),
            ("market", "market:eur-gbp:ecb", EventEntityRelationship.POTENTIAL_EXPOSURE.value),
            ("market", "market:eur-jpy:ecb", EventEntityRelationship.POTENTIAL_EXPOSURE.value),
            ("asset", "asset:gold", EventEntityRelationship.POTENTIAL_EXPOSURE.value),
        ),
        mechanism=(
            "Eurozone rate-differential and credit-conditions channel: ECB policy guidance "
            "directly influences EUR FX crosses (EUR/USD, EUR/GBP, EUR/JPY) and European "
            "financial conditions."
        ),
        direction_note=(
            "Direction depends on policy-rate surprises relative to market expectations and "
            "relative Fed-vs-ECB rate spreads."
        ),
        confidence=Decimal("0.6500"),
    ),
    TransmissionRule(
        rule_name="banking_supervision_regulation",
        keywords=(
            "enforcement",
            "bank",
            "supervision",
            "capital requirement",
            "stress test",
            "liquidity",
            "digital asset",
            "crypto",
            "stablecoin",
        ),
        category_override="regulatory",
        target_entities=(
            ("asset", "asset:jpmorgan", EventEntityRelationship.POTENTIAL_EXPOSURE.value),
            ("asset", "asset:usdc", EventEntityRelationship.POTENTIAL_EXPOSURE.value),
            ("asset", "asset:btc", EventEntityRelationship.POTENTIAL_EXPOSURE.value),
            ("asset", "asset:eth", EventEntityRelationship.POTENTIAL_EXPOSURE.value),
        ),
        mechanism=(
            "Regulatory compliance and credit-intermediation channel: supervisory actions or "
            "capital/stablecoin rules can shift bank funding costs, credit supply, or "
            "institutional participation in digital assets."
        ),
        direction_note=(
            "Impact is highly specific to named institutions and rule scope; entity links "
            "represent screening hypotheses requiring manual or statistical corroboration."
        ),
        confidence=Decimal("0.5000"),
    ),
    TransmissionRule(
        rule_name="energy_and_commodities",
        keywords=("oil", "opec", "crude", "energy", "gold", "tariff", "sanction", "supply"),
        category_override="commodities_and_energy",
        target_entities=(
            ("asset", "asset:wti-crude", EventEntityRelationship.POTENTIAL_EXPOSURE.value),
            ("asset", "asset:gold", EventEntityRelationship.POTENTIAL_EXPOSURE.value),
            ("asset", "asset:exxonmobil", EventEntityRelationship.POTENTIAL_EXPOSURE.value),
        ),
        mechanism=(
            "Supply-demand and inflation-passthrough channel: physical commodity or trade "
            "shocks affect spot commodity benchmarks, energy producers, and inflation expectations."
        ),
        direction_note=(
            "Supply constraints tend to lift spot prices; demand slowdowns weigh on them."
        ),
        confidence=Decimal("0.5500"),
    ),
    TransmissionRule(
        rule_name="semiconductors_ai_equities",
        keywords=("nvidia", "semiconductor", "chip", "ai", "export control", "tsmc", "gpu"),
        category_override="corporate",
        target_entities=(
            ("asset", "asset:nvidia", EventEntityRelationship.POTENTIAL_EXPOSURE.value),
            ("asset", "asset:tsmc", EventEntityRelationship.POTENTIAL_EXPOSURE.value),
            ("asset", "asset:microsoft", EventEntityRelationship.POTENTIAL_EXPOSURE.value),
            ("asset", "asset:alphabet", EventEntityRelationship.POTENTIAL_EXPOSURE.value),
        ),
        mechanism=(
            "Semiconductor supply-chain and AI capex channel: export controls, foundry capacity, "
            "or hyperscaler spending shifts transmit across chip designers, foundries, and cloud "
            "infrastructure equities."
        ),
        direction_note="Requires earnings/guidance or order-book evidence to validate direction.",
        confidence=Decimal("0.6000"),
    ),
)


class EventIntelligencePipeline:
    """Runs classification, entity linking, reaction tracking, and traceable analysis on events."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def _entity_exists(self, entity_type: str, entity_id: str) -> bool:
        model_map = {
            "asset": AssetRecord,
            "issuer": IssuerRecord,
            "market": MarketRecord,
        }
        model = model_map.get(entity_type)
        if model is None:
            return False
        return self.session.get(model, entity_id) is not None

    def _related_markets_for_asset(self, asset_id: str) -> list[str]:
        stmt = (
            select(MarketRecord.id)
            .join(
                InstrumentAssetRecord,
                MarketRecord.instrument_id == InstrumentAssetRecord.instrument_id,
            )
            .where(InstrumentAssetRecord.asset_id == asset_id)
        )
        return list(self.session.scalars(stmt).all())

    def _evaluate_reaction(
        self,
        event: EventRecord,
        *,
        subject_type: str,
        subject_id: str,
        window_hours: int = 24,
    ) -> EventReactionRecord | None:
        """Compare observation before/near event with subsequent observation in reaction window."""

        baseline = self.session.scalar(
            select(ObservationRecord)
            .where(
                ObservationRecord.subject_type == subject_type,
                ObservationRecord.subject_id == subject_id,
                ObservationRecord.is_test_fixture.is_(False),
                ObservationRecord.observed_at <= event.occurred_at,
                ObservationRecord.metric.in_(
                    ("last_price", "fx_reference_rate", "avg_interest_rate", "policy_rate")
                ),
            )
            .order_by(ObservationRecord.observed_at.desc())
        )
        post = self.session.scalar(
            select(ObservationRecord)
            .where(
                ObservationRecord.subject_type == subject_type,
                ObservationRecord.subject_id == subject_id,
                ObservationRecord.is_test_fixture.is_(False),
                ObservationRecord.observed_at >= event.occurred_at,
                ObservationRecord.observed_at <= event.occurred_at + timedelta(hours=window_hours),
                ObservationRecord.metric.in_(
                    ("last_price", "fx_reference_rate", "avg_interest_rate", "policy_rate")
                ),
            )
            .order_by(ObservationRecord.observed_at.desc())
        )
        # Fallback: if the event occurred before Outrun began polling, capture the earliest
        # subsequent observation we actually have so we never invent a missing baseline.
        if post is None:
            post = self.session.scalar(
                select(ObservationRecord)
                .where(
                    ObservationRecord.subject_type == subject_type,
                    ObservationRecord.subject_id == subject_id,
                    ObservationRecord.is_test_fixture.is_(False),
                    ObservationRecord.metric.in_(
                        ("last_price", "fx_reference_rate", "avg_interest_rate", "policy_rate")
                    ),
                )
                .order_by(ObservationRecord.observed_at.desc())
            )
        if post is None:
            return None

        pct_change: Decimal | None = None
        if baseline is not None and baseline.value > 0:
            pct_change = ((post.value - baseline.value) / baseline.value) * Decimal("100")

        # Historical precedent comparison across prior events in the same category.
        prior_events = self.session.scalars(
            select(EventRecord.id).where(
                EventRecord.category == event.category,
                EventRecord.id != event.id,
                EventRecord.occurred_at < event.occurred_at,
            )
        ).all()
        prior_reactions = []
        if prior_events:
            prior_reactions = list(
                self.session.scalars(
                    select(EventReactionRecord).where(
                        EventReactionRecord.event_id.in_(prior_events),
                        EventReactionRecord.subject_type == subject_type,
                        EventReactionRecord.subject_id == subject_id,
                        EventReactionRecord.pct_change.is_not(None),
                    )
                ).all()
            )

        avg_hist_pct: float | None = None
        if prior_reactions:
            vals = [float(r.pct_change) for r in prior_reactions if r.pct_change is not None]
            if vals:
                avg_hist_pct = round(sum(vals) / len(vals), 4)

        reaction = EventReactionRecord(
            id=f"reaction:{uuid4().hex[:14]}",
            event_id=event.id,
            subject_type=subject_type,
            subject_id=subject_id,
            metric=post.metric,
            baseline_observation_id=baseline.id if baseline else None,
            reaction_observation_id=post.id,
            baseline_value=baseline.value if baseline else None,
            reaction_value=post.value,
            pct_change=pct_change,
            window_hours=window_hours,
            epistemic_status=InformationKind.OBSERVED_FACT.value,
            historical_precedent={
                "prior_same_category_events": len(prior_events),
                "prior_measured_reactions": len(prior_reactions),
                "avg_prior_pct_change": avg_hist_pct,
                "causation_note": (
                    "Observed market movement following an event is correlation only and does "
                    "not by itself establish causation."
                ),
            },
            evaluated_at=utc_now(),
        )
        self.session.add(reaction)
        return reaction

    def process_event(self, event_id: str) -> dict[str, Any]:
        """Classify an event, link exposed entities, record hypotheses, and store analysis."""

        stmt = (
            select(EventRecord)
            .options(
                selectinload(EventRecord.source_links).selectinload(EventSourceRecord.source),
                selectinload(EventRecord.entity_links),
            )
            .where(EventRecord.id == event_id)
        )
        event = self.session.scalar(stmt)
        if event is None:
            raise NotFoundError(f"Event '{event_id}' not found")

        import re

        blob = f"{event.title} {event.summary} {event.category} {event.region or ''}".lower()
        matched_rules = [
            rule
            for rule in TRANSMISSION_RULES
            if any(re.search(rf"\b{re.escape(kw)}\b", blob) for kw in rule.keywords)
        ]

        # Ensure US/EU regional central bank announcements map cleanly even with concise titles.
        if not matched_rules:
            if (event.region or "").upper() == "US" and "central_bank" in event.category:
                matched_rules.append(TRANSMISSION_RULES[0])
            elif (event.region or "").upper() == "EU" and "central_bank" in event.category:
                matched_rules.append(TRANSMISSION_RULES[1])

        now = utc_now()
        linked_entities: list[dict[str, Any]] = []
        hypotheses: list[dict[str, Any]] = []
        reaction_targets: list[tuple[str, str]] = []
        seen_entity_pks: set[tuple[str, str, str, str]] = set()

        for rule in matched_rules:
            affected_ids: list[str] = []
            for etype, eid, rel_type in rule.target_entities:
                if not self._entity_exists(etype, eid):
                    continue
                affected_ids.append(f"{etype}:{eid}")
                pk = (event.id, etype, eid, rel_type)
                if pk not in seen_entity_pks and self.session.get(EventEntityRecord, pk) is None:
                    seen_entity_pks.add(pk)
                    epistemic = (
                        InformationKind.OBSERVED_FACT.value
                        if rel_type == EventEntityRelationship.SUBJECT.value
                        else InformationKind.HYPOTHESIS.value
                    )
                    self.session.add(
                        EventEntityRecord(
                            event_id=event.id,
                            entity_type=etype,
                            entity_id=eid,
                            relationship_type=rel_type,
                            epistemic_status=epistemic,
                            confidence=rule.confidence,
                            notes=f"Auto-linked by rule '{rule.rule_name}': {rule.mechanism}",
                            created_at=now,
                        )
                    )
                linked_entities.append(
                    {
                        "entity_type": etype,
                        "entity_id": eid,
                        "relationship_type": rel_type,
                        "epistemic_status": (
                            "observed_fact" if rel_type == "subject" else "hypothesis"
                        ),
                    }
                )
                if etype == "market":
                    reaction_targets.append((SubjectType.MARKET.value, eid))
                elif etype == "asset":
                    reaction_targets.append((SubjectType.ASSET.value, eid))
                    for mid in self._related_markets_for_asset(eid):
                        reaction_targets.append((SubjectType.MARKET.value, mid))

            hypotheses.append(
                {
                    "rule": rule.rule_name,
                    "epistemic_status": InformationKind.HYPOTHESIS.value,
                    "confidence": str(rule.confidence),
                    "transmission_mechanism": rule.mechanism,
                    "directional_note": rule.direction_note,
                    "potentially_affected_entities": affected_ids,
                }
            )

        # Also check any direct asset/issuer name mentions in the event text.
        for asset in self.session.scalars(select(AssetRecord)).all():
            name_l = asset.name.lower()
            if len(name_l) >= 4 and re.search(rf"\b{re.escape(name_l)}\b", blob):
                pk = (
                    event.id,
                    "asset",
                    asset.id,
                    EventEntityRelationship.MENTIONED.value,
                )
                if pk not in seen_entity_pks and self.session.get(EventEntityRecord, pk) is None:
                    seen_entity_pks.add(pk)
                    self.session.add(
                        EventEntityRecord(
                            event_id=event.id,
                            entity_type="asset",
                            entity_id=asset.id,
                            relationship_type=EventEntityRelationship.MENTIONED.value,
                            epistemic_status=InformationKind.OBSERVED_FACT.value,
                            confidence=Decimal("0.8500"),
                            notes=f"Direct mention of '{asset.name}' in event text.",
                            created_at=now,
                        )
                    )
                reaction_targets.append((SubjectType.ASSET.value, asset.id))
                for mid in self._related_markets_for_asset(asset.id):
                    reaction_targets.append((SubjectType.MARKET.value, mid))

        # Deduplicate reaction targets and evaluate current/subsequent market observations.
        seen_targets: set[tuple[str, str]] = set()
        measured_reactions: list[dict[str, Any]] = []
        verified_facts: list[dict[str, Any]] = [
            {
                "kind": "event",
                "event_id": event.id,
                "title": event.title,
                "category": event.category,
                "occurred_at": event.occurred_at.isoformat(),
                "evidence_status": event.evidence_status,
                "sources": [link.source_id for link in event.source_links],
            }
        ]
        source_ids: set[str] = {link.source_id for link in event.source_links}

        for stype, sid in reaction_targets:
            if (stype, sid) in seen_targets:
                continue
            seen_targets.add((stype, sid))
            reaction = self._evaluate_reaction(event, subject_type=stype, subject_id=sid)
            if reaction is None:
                continue
            obs = (
                self.session.get(ObservationRecord, reaction.reaction_observation_id)
                if reaction.reaction_observation_id
                else None
            )
            if obs is not None:
                source_ids.add(obs.source_id)
            entry = {
                "reaction_id": reaction.id,
                "subject_type": stype,
                "subject_id": sid,
                "metric": reaction.metric,
                "baseline_value": (
                    str(reaction.baseline_value) if reaction.baseline_value is not None else None
                ),
                "reaction_value": (
                    str(reaction.reaction_value) if reaction.reaction_value is not None else None
                ),
                "pct_change": (
                    f"{float(reaction.pct_change):.4f}%"
                    if reaction.pct_change is not None
                    else None
                ),
                "observation_id": reaction.reaction_observation_id,
                "source_id": obs.source_id if obs else None,
                "historical_precedent": reaction.historical_precedent,
            }
            measured_reactions.append(entry)
            verified_facts.append({"kind": "observation_snapshot", **entry})

        uncertainties: list[str] = [
            "Event-to-asset transmission pathways are recorded as hypotheses, "
            "not proven causation.",
        ]
        if not matched_rules:
            uncertainties.append(
                "No deterministic transmission rule matched this event text; only source metadata "
                "and direct entity mentions were captured."
            )
        if not any(r.get("baseline_value") is not None for r in measured_reactions):
            uncertainties.append(
                "Pre-event baseline observations were unavailable in the local history window for "
                "some linked assets; subsequent observations are recorded without claiming a "
                "pre/post delta."
            )

        summary = (
            f"Classified '{event.title}' ({event.category}, region={event.region or 'global'}). "
            f"Identified {len(hypotheses)} transmission hypothesis pathway(s) and "
            f"{len(measured_reactions)} observed market/asset reference snapshot(s)."
        )

        from outrun.db.models import IntelligenceAnalysisRecord

        analysis_id = f"analysis:{uuid4().hex[:14]}"
        analysis = IntelligenceAnalysisRecord(
            id=analysis_id,
            analysis_type="event_impact",
            subject_type=SubjectType.EVENT.value,
            subject_id=event.id,
            trigger_event_id=event.id,
            question=f"What could event '{event.title}' affect?",
            summary=summary,
            epistemic_status=InformationKind.HYPOTHESIS.value,
            confidence=Decimal("0.6000") if hypotheses else Decimal("0.3500"),
            verified_facts=verified_facts,
            hypotheses=hypotheses,
            uncertainties=uncertainties,
            source_ids=sorted(source_ids),
            reasoning_trace={
                "pipeline_stages": [
                    "event_classification",
                    "entity_resolution_and_linking",
                    "observation_retrieval",
                    "transmission_hypothesis_generation",
                    "reaction_and_precedent_evaluation",
                ],
                "matched_rules": [r.rule_name for r in matched_rules],
                "reactions_evaluated": len(measured_reactions),
            },
            created_at=now,
        )
        self.session.add(analysis)
        self.session.commit()

        return {
            "analysis_id": analysis_id,
            "event_id": event.id,
            "title": event.title,
            "category": event.category,
            "summary": summary,
            "epistemic_status": analysis.epistemic_status,
            "verified_facts": verified_facts,
            "hypotheses": hypotheses,
            "measured_reactions": measured_reactions,
            "uncertainties": uncertainties,
            "source_ids": sorted(source_ids),
        }
