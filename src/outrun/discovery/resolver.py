"""Automatic entity discovery, canonical resolution, and ambiguity flagging."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from outrun.db.models import (
    AssetRecord,
    DiscoveryCandidateRecord,
    InstrumentAssetRecord,
    InstrumentRecord,
    IssuerRecord,
    MarketRecord,
    VenueRecord,
    utc_now,
)
from outrun.errors import NotFoundError, ValidationError
from outrun.ingestion.base import DiscoveredEntity


@dataclass(slots=True)
class DiscoveryOutcome:
    candidate_id: str
    resolution_status: str  # auto_created, matched_existing, needs_review
    resolved_entity_id: str | None
    created_new_candidate: bool
    ambiguity_reason: str | None = None


class EntityDiscoveryService:
    """Resolves incoming entities against canonical registry records and flags ambiguity."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def _find_matches(self, entity: DiscoveredEntity) -> tuple[list[str], str | None]:
        """Return candidate matching canonical IDs and an optional match reason."""

        etype = entity.entity_type
        model_map = {
            "issuer": IssuerRecord,
            "asset": AssetRecord,
            "instrument": InstrumentRecord,
            "venue": VenueRecord,
            "market": MarketRecord,
        }
        model = model_map.get(etype)
        if model is None:
            return [], None

        # 1. Exact canonical ID match
        if self.session.get(model, entity.proposed_canonical_id) is not None:
            return [entity.proposed_canonical_id], "exact_canonical_id"

        # 2. Authoritative external identifier match (CIK, ISO-4217, kraken_asset, etc.)
        strong_keys = ("cik", "iso_4217", "kraken_asset")
        for key in strong_keys:
            target_val = entity.identifiers.get(key)
            if not target_val:
                continue
            rows = self.session.scalars(select(model)).all()
            matched_ids = [
                r.id
                for r in rows
                if isinstance(getattr(r, "identifiers", None), dict)
                and str(r.identifiers.get(key, "")).upper() == str(target_val).upper()
            ]
            if matched_ids:
                return matched_ids, f"identifier:{key}"

        # 3. For markets, check unique (instrument_id, venue_id, quote_currency, market_type)
        if etype == "market" and entity.instrument_id and entity.venue_id and entity.quote_currency:
            existing_market = self.session.scalar(
                select(MarketRecord).where(
                    MarketRecord.instrument_id == entity.instrument_id,
                    MarketRecord.venue_id == entity.venue_id,
                    MarketRecord.quote_currency == entity.quote_currency,
                    MarketRecord.market_type == (entity.market_type or "spot"),
                )
            )
            if existing_market is not None:
                return [existing_market.id], "market_tuple"

        # 4. Symbol / exact name match (can legitimately be ambiguous across distinct entities!)
        if etype == "instrument" and entity.symbol:
            rows = self.session.scalars(
                select(InstrumentRecord).where(
                    func.lower(InstrumentRecord.symbol) == entity.symbol.lower()
                )
            ).all()
            if rows:
                return [r.id for r in rows], "symbol"

        if etype == "asset":
            rows = self.session.scalars(
                select(AssetRecord).where(
                    func.lower(AssetRecord.name) == entity.proposed_name.lower()
                )
            ).all()
            if rows:
                return [r.id for r in rows], "name"
            if entity.symbol:
                all_assets = self.session.scalars(select(AssetRecord)).all()
                sym_matches = [
                    a.id
                    for a in all_assets
                    if isinstance(a.identifiers, dict)
                    and (
                        str(a.identifiers.get("primary_ticker", "")).upper()
                        == entity.symbol.upper()
                        or str(a.identifiers.get("symbol", "")).upper() == entity.symbol.upper()
                        or str(a.identifiers.get("iso_4217", "")).upper() == entity.symbol.upper()
                    )
                ]
                if sym_matches:
                    return sym_matches, "asset_symbol"

        if etype == "issuer":
            rows = self.session.scalars(
                select(IssuerRecord).where(
                    func.lower(IssuerRecord.name) == entity.proposed_name.lower()
                )
            ).all()
            if rows:
                return [r.id for r in rows], "name"

        return [], None

    def _create_entity(
        self,
        entity: DiscoveredEntity,
        source_id: str,
        id_remap: dict[str, str],
    ) -> tuple[str | None, str | None]:
        """Materialize a clearly resolved canonical entity; returns (entity_id, failure_reason)."""

        now = utc_now()
        meta = {
            "record_origin": "autonomous_discovery",
            "live_observation": False,
            "external_identifier": entity.external_identifier,
        }

        if entity.entity_type == "issuer":
            self.session.add(
                IssuerRecord(
                    id=entity.proposed_canonical_id,
                    name=entity.proposed_name,
                    legal_name=entity.proposed_name,
                    issuer_type=entity.issuer_type or "corporation",
                    jurisdiction=entity.jurisdiction,
                    identifiers=dict(entity.identifiers),
                    status="active",
                    source_id=source_id,
                    extra_metadata=meta,
                    created_at=now,
                    updated_at=now,
                )
            )
            self.session.flush()
            return entity.proposed_canonical_id, None

        if entity.entity_type == "asset":
            resolved_issuer = (
                id_remap.get(entity.issuer_id, entity.issuer_id) if entity.issuer_id else None
            )
            if resolved_issuer and self.session.get(IssuerRecord, resolved_issuer) is None:
                resolved_issuer = None
            self.session.add(
                AssetRecord(
                    id=entity.proposed_canonical_id,
                    name=entity.proposed_name,
                    asset_class=entity.asset_class or "other",
                    issuer_id=resolved_issuer,
                    identifiers=dict(entity.identifiers),
                    status="active",
                    source_id=source_id,
                    extra_metadata=meta,
                    created_at=now,
                    updated_at=now,
                )
            )
            self.session.flush()
            return entity.proposed_canonical_id, None

        if entity.entity_type == "instrument":
            resolved_issuer = (
                id_remap.get(entity.issuer_id, entity.issuer_id) if entity.issuer_id else None
            )
            if resolved_issuer and self.session.get(IssuerRecord, resolved_issuer) is None:
                resolved_issuer = None

            resolved_assets: list[str] = []
            for raw_aid in entity.linked_asset_ids:
                aid = id_remap.get(raw_aid, raw_aid)
                if self.session.get(AssetRecord, aid) is None:
                    return None, f"Underlying asset '{aid}' does not exist yet"
                resolved_assets.append(aid)

            self.session.add(
                InstrumentRecord(
                    id=entity.proposed_canonical_id,
                    name=entity.proposed_name,
                    kind=entity.instrument_kind or "other",
                    symbol=entity.symbol,
                    issuer_id=resolved_issuer,
                    identifiers=dict(entity.identifiers),
                    status="active",
                    source_id=source_id,
                    extra_metadata=meta,
                    created_at=now,
                    updated_at=now,
                )
            )
            self.session.flush()
            for aid in resolved_assets:
                if (
                    self.session.get(InstrumentAssetRecord, (entity.proposed_canonical_id, aid))
                    is None
                ):
                    self.session.add(
                        InstrumentAssetRecord(
                            instrument_id=entity.proposed_canonical_id,
                            asset_id=aid,
                            relationship_role="underlying",
                            weight=Decimal("1"),
                            created_at=now,
                        )
                    )
            self.session.flush()
            return entity.proposed_canonical_id, None

        if entity.entity_type == "market":
            inst_id = (
                id_remap.get(entity.instrument_id, entity.instrument_id)
                if entity.instrument_id
                else None
            )
            venue_id = id_remap.get(entity.venue_id, entity.venue_id) if entity.venue_id else None
            if not inst_id or self.session.get(InstrumentRecord, inst_id) is None:
                return None, f"Instrument '{inst_id}' does not exist yet"
            if not venue_id or self.session.get(VenueRecord, venue_id) is None:
                return None, f"Venue '{venue_id}' does not exist yet"
            quote_asset_id = (
                id_remap.get(entity.quote_asset_id, entity.quote_asset_id)
                if entity.quote_asset_id
                else None
            )
            if quote_asset_id and self.session.get(AssetRecord, quote_asset_id) is None:
                quote_asset_id = None

            self.session.add(
                MarketRecord(
                    id=entity.proposed_canonical_id,
                    instrument_id=inst_id,
                    venue_id=venue_id,
                    quote_currency=entity.quote_currency or "USD",
                    quote_asset_id=quote_asset_id,
                    venue_symbol=entity.venue_symbol,
                    market_type=entity.market_type or "spot",
                    status="active",
                    source_id=source_id,
                    extra_metadata=meta,
                    created_at=now,
                    updated_at=now,
                )
            )
            self.session.flush()
            return entity.proposed_canonical_id, None

        return None, f"Auto-creation not supported for entity_type '{entity.entity_type}'"

    def process_discoveries(
        self,
        discoveries: list[DiscoveredEntity],
        *,
        source_id: str,
    ) -> list[DiscoveryOutcome]:
        """Resolve a batch of discovered entities incrementally and idempotently."""

        outcomes: list[DiscoveryOutcome] = []
        id_remap: dict[str, str] = {}
        now = utc_now()

        for entity in discoveries:
            existing_candidate = self.session.scalar(
                select(DiscoveryCandidateRecord).where(
                    DiscoveryCandidateRecord.source_id == source_id,
                    DiscoveryCandidateRecord.entity_type == entity.entity_type,
                    DiscoveryCandidateRecord.external_identifier == entity.external_identifier,
                )
            )
            if existing_candidate is not None:
                if existing_candidate.resolved_entity_id:
                    id_remap[entity.proposed_canonical_id] = existing_candidate.resolved_entity_id
                outcomes.append(
                    DiscoveryOutcome(
                        candidate_id=existing_candidate.id,
                        resolution_status=existing_candidate.resolution_status,
                        resolved_entity_id=existing_candidate.resolved_entity_id,
                        created_new_candidate=False,
                        ambiguity_reason=existing_candidate.ambiguity_reason,
                    )
                )
                continue

            matches, match_reason = self._find_matches(entity)
            cand_id = f"discovery:{uuid4().hex[:14]}"

            if len(matches) == 1:
                resolved_id = matches[0]
                id_remap[entity.proposed_canonical_id] = resolved_id
                # Symbol-only matches across instruments can be ambiguous unless identifiers align.
                if match_reason == "symbol" and not entity.identifiers.get("cik"):
                    status = "needs_review"
                    confidence = Decimal("0.6000")
                    ambiguity = (
                        f"Matched existing {entity.entity_type} '{resolved_id}' by ticker symbol "
                        f"'{entity.symbol}' only; flagged for canonical identity review."
                    )
                else:
                    status = "matched_existing"
                    confidence = Decimal("0.9500")
                    ambiguity = None

                record = DiscoveryCandidateRecord(
                    id=cand_id,
                    source_id=source_id,
                    entity_type=entity.entity_type,
                    external_identifier=entity.external_identifier,
                    proposed_canonical_id=entity.proposed_canonical_id,
                    proposed_name=entity.proposed_name,
                    resolution_status=status,
                    resolved_entity_id=resolved_id,
                    confidence=confidence,
                    ambiguity_reason=ambiguity,
                    evidence={
                        **entity.evidence,
                        "match_reason": match_reason,
                        "candidate_matches": matches,
                    },
                    created_at=now,
                    updated_at=now,
                )
                self.session.add(record)
                outcomes.append(
                    DiscoveryOutcome(
                        candidate_id=cand_id,
                        resolution_status=status,
                        resolved_entity_id=resolved_id,
                        created_new_candidate=True,
                        ambiguity_reason=ambiguity,
                    )
                )
                continue

            if len(matches) > 1:
                ambiguity = (
                    f"Ambiguous match via {match_reason}: multiple existing "
                    f"{entity.entity_type} records matched ({', '.join(matches)}). "
                    "Flagged for review instead of silently linking."
                )
                record = DiscoveryCandidateRecord(
                    id=cand_id,
                    source_id=source_id,
                    entity_type=entity.entity_type,
                    external_identifier=entity.external_identifier,
                    proposed_canonical_id=entity.proposed_canonical_id,
                    proposed_name=entity.proposed_name,
                    resolution_status="needs_review",
                    resolved_entity_id=None,
                    confidence=Decimal("0.4000"),
                    ambiguity_reason=ambiguity,
                    evidence={
                        **entity.evidence,
                        "match_reason": match_reason,
                        "candidate_matches": matches,
                    },
                    created_at=now,
                    updated_at=now,
                )
                self.session.add(record)
                outcomes.append(
                    DiscoveryOutcome(
                        candidate_id=cand_id,
                        resolution_status="needs_review",
                        resolved_entity_id=None,
                        created_new_candidate=True,
                        ambiguity_reason=ambiguity,
                    )
                )
                continue

            # No existing matches: auto-create if permitted and unambiguous.
            created_id: str | None = None
            failure_reason: str | None = None
            if entity.auto_create_allowed:
                created_id, failure_reason = self._create_entity(entity, source_id, id_remap)

            if created_id is not None:
                id_remap[entity.proposed_canonical_id] = created_id
                status = "auto_created"
                confidence = Decimal("0.9000")
                ambiguity = None
            else:
                status = "needs_review"
                confidence = Decimal("0.5000")
                ambiguity = failure_reason or "Auto-creation disabled for this discovery source."

            record = DiscoveryCandidateRecord(
                id=cand_id,
                source_id=source_id,
                entity_type=entity.entity_type,
                external_identifier=entity.external_identifier,
                proposed_canonical_id=entity.proposed_canonical_id,
                proposed_name=entity.proposed_name,
                resolution_status=status,
                resolved_entity_id=created_id,
                confidence=confidence,
                ambiguity_reason=ambiguity,
                evidence=dict(entity.evidence),
                created_at=now,
                updated_at=now,
            )
            self.session.add(record)
            outcomes.append(
                DiscoveryOutcome(
                    candidate_id=cand_id,
                    resolution_status=status,
                    resolved_entity_id=created_id,
                    created_new_candidate=True,
                    ambiguity_reason=ambiguity,
                )
            )

        self.session.commit()
        return outcomes

    def list_candidates(
        self,
        *,
        resolution_status: str | None = None,
        entity_type: str | None = None,
        source_id: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[DiscoveryCandidateRecord], int]:
        stmt = select(DiscoveryCandidateRecord)
        if resolution_status:
            stmt = stmt.where(DiscoveryCandidateRecord.resolution_status == resolution_status)
        if entity_type:
            stmt = stmt.where(DiscoveryCandidateRecord.entity_type == entity_type)
        if source_id:
            stmt = stmt.where(DiscoveryCandidateRecord.source_id == source_id)
        total = self.session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        rows = self.session.scalars(
            stmt.order_by(
                DiscoveryCandidateRecord.created_at.desc(),
                DiscoveryCandidateRecord.id.asc(),
            )
            .limit(limit)
            .offset(offset)
        ).all()
        return list(rows), total

    def review_candidate(
        self,
        candidate_id: str,
        *,
        decision: str,
        resolved_entity_id: str | None = None,
        notes: str | None = None,
    ) -> DiscoveryCandidateRecord:
        record = self.session.get(DiscoveryCandidateRecord, candidate_id)
        if record is None:
            raise NotFoundError(f"Discovery candidate '{candidate_id}' not found")
        if decision not in ("approved", "rejected"):
            raise ValidationError("decision must be 'approved' or 'rejected'")

        record.resolution_status = decision
        if resolved_entity_id is not None:
            record.resolved_entity_id = resolved_entity_id
        if notes:
            updated_evidence = dict(record.evidence or {})
            updated_evidence["review_notes"] = notes
            record.evidence = updated_evidence
        record.updated_at = utc_now()
        self.session.commit()
        self.session.refresh(record)
        return record
