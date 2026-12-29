"""Registry service for canonical financial entities and cross-registry search."""

from __future__ import annotations

from uuid import uuid4

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from outrun.db.models import (
    AssetRecord,
    DataSourceRecord,
    EventRecord,
    InstrumentAssetRecord,
    InstrumentRecord,
    IssuerRecord,
    MarketRecord,
    VenueRecord,
    utc_now,
)
from outrun.domain import SubjectType
from outrun.errors import ConflictError, NotFoundError, ReferenceNotFoundError, ValidationError
from outrun.schemas import (
    AssetCreate,
    AssetResponse,
    AssetUpdate,
    DataSourceCreate,
    DataSourceResponse,
    DataSourceUpdate,
    InstrumentAssetLinkCreate,
    InstrumentAssetLinkResponse,
    InstrumentCreate,
    InstrumentResponse,
    InstrumentUpdate,
    IssuerCreate,
    IssuerResponse,
    IssuerUpdate,
    MarketCreate,
    MarketResponse,
    MarketUpdate,
    PaginatedResponse,
    SearchHit,
    VenueCreate,
    VenueResponse,
    VenueUpdate,
)

from .mappers import (
    to_asset_response,
    to_data_source_response,
    to_instrument_asset_link_response,
    to_instrument_response,
    to_issuer_response,
    to_market_response,
    to_venue_response,
)


def _new_canonical_id(prefix: str) -> str:
    return f"{prefix}:{uuid4().hex[:16]}"


class RegistryService:
    """Manages canonical records, referential integrity, and search across Outrun's registry."""

    def __init__(self, session: Session) -> None:
        self.session = session

    # --- Reference Validation Helpers ---

    def ensure_entity_exists(self, entity_type: SubjectType, entity_id: str) -> None:
        model_map = {
            SubjectType.ASSET: AssetRecord,
            SubjectType.INSTRUMENT: InstrumentRecord,
            SubjectType.ISSUER: IssuerRecord,
            SubjectType.VENUE: VenueRecord,
            SubjectType.MARKET: MarketRecord,
            SubjectType.EVENT: EventRecord,
        }
        model = model_map[entity_type]
        if self.session.get(model, entity_id) is None:
            raise ReferenceNotFoundError(
                f"{entity_type.value.capitalize()} '{entity_id}' does not exist"
            )

    def _ensure_source_exists(self, source_id: str | None) -> None:
        if source_id is not None and self.session.get(DataSourceRecord, source_id) is None:
            raise ReferenceNotFoundError(f"Data source '{source_id}' does not exist")

    def _ensure_issuer_exists(self, issuer_id: str | None, label: str = "Issuer") -> None:
        if issuer_id is not None and self.session.get(IssuerRecord, issuer_id) is None:
            raise ReferenceNotFoundError(f"{label} '{issuer_id}' does not exist")

    def _ensure_asset_exists(self, asset_id: str | None, label: str = "Asset") -> None:
        if asset_id is not None and self.session.get(AssetRecord, asset_id) is None:
            raise ReferenceNotFoundError(f"{label} '{asset_id}' does not exist")

    # --- Data Sources ---

    def create_source(self, payload: DataSourceCreate) -> DataSourceResponse:
        source_id = payload.id or _new_canonical_id("source")
        if self.session.get(DataSourceRecord, source_id) is not None:
            raise ConflictError(f"Data source '{source_id}' already exists")

        now = utc_now()
        record = DataSourceRecord(
            id=source_id,
            name=payload.name,
            source_type=payload.source_type.value,
            publisher=payload.publisher,
            url=payload.url,
            description=payload.description,
            reliability_tier=payload.reliability_tier.value,
            default_evidence_status=payload.default_evidence_status.value,
            is_active=payload.is_active,
            extra_metadata=payload.metadata,
            created_at=now,
            updated_at=now,
        )
        self.session.add(record)
        self.session.commit()
        self.session.refresh(record)
        return to_data_source_response(record)

    def get_source(self, source_id: str) -> DataSourceResponse:
        record = self.session.get(DataSourceRecord, source_id)
        if record is None:
            raise NotFoundError(f"Data source '{source_id}' not found")
        return to_data_source_response(record)

    def update_source(self, source_id: str, payload: DataSourceUpdate) -> DataSourceResponse:
        record = self.session.get(DataSourceRecord, source_id)
        if record is None:
            raise NotFoundError(f"Data source '{source_id}' not found")

        fields = payload.model_fields_set
        if "name" in fields and payload.name is not None:
            record.name = payload.name
        if "source_type" in fields and payload.source_type is not None:
            record.source_type = payload.source_type.value
        if "publisher" in fields:
            record.publisher = payload.publisher
        if "url" in fields:
            record.url = payload.url
        if "description" in fields:
            record.description = payload.description
        if "reliability_tier" in fields and payload.reliability_tier is not None:
            record.reliability_tier = payload.reliability_tier.value
        if "default_evidence_status" in fields and payload.default_evidence_status is not None:
            record.default_evidence_status = payload.default_evidence_status.value
        if "is_active" in fields and payload.is_active is not None:
            record.is_active = payload.is_active
        if "metadata" in fields and payload.metadata is not None:
            record.extra_metadata = payload.metadata

        record.updated_at = utc_now()
        self.session.commit()
        self.session.refresh(record)
        return to_data_source_response(record)

    def list_sources(
        self,
        *,
        q: str | None = None,
        source_type: str | None = None,
        reliability_tier: str | None = None,
        is_active: bool | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> PaginatedResponse[DataSourceResponse]:
        stmt = select(DataSourceRecord)
        if q:
            pattern = f"%{q.strip()}%"
            stmt = stmt.where(
                or_(
                    DataSourceRecord.id.ilike(pattern),
                    DataSourceRecord.name.ilike(pattern),
                    DataSourceRecord.publisher.ilike(pattern),
                )
            )
        if source_type:
            stmt = stmt.where(DataSourceRecord.source_type == source_type)
        if reliability_tier:
            stmt = stmt.where(DataSourceRecord.reliability_tier == reliability_tier)
        if is_active is not None:
            stmt = stmt.where(DataSourceRecord.is_active == is_active)

        total = self.session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        rows = (
            self.session.scalars(
                stmt.order_by(DataSourceRecord.created_at.desc(), DataSourceRecord.id.asc())
                .limit(limit)
                .offset(offset)
            )
            .all()
        )
        return PaginatedResponse(
            items=[to_data_source_response(r) for r in rows],
            total=total,
            limit=limit,
            offset=offset,
            has_more=(offset + len(rows)) < total,
        )

    # --- Issuers ---

    def create_issuer(self, payload: IssuerCreate) -> IssuerResponse:
        issuer_id = payload.id or _new_canonical_id("issuer")
        if self.session.get(IssuerRecord, issuer_id) is not None:
            raise ConflictError(f"Issuer '{issuer_id}' already exists")
        self._ensure_source_exists(payload.source_id)

        now = utc_now()
        record = IssuerRecord(
            id=issuer_id,
            name=payload.name,
            legal_name=payload.legal_name,
            issuer_type=payload.issuer_type.value,
            jurisdiction=payload.jurisdiction,
            website=payload.website,
            description=payload.description,
            identifiers=payload.identifiers,
            status=payload.status.value,
            source_id=payload.source_id,
            extra_metadata=payload.metadata,
            created_at=now,
            updated_at=now,
        )
        self.session.add(record)
        self.session.commit()
        self.session.refresh(record)
        return to_issuer_response(record)

    def get_issuer(self, issuer_id: str) -> IssuerResponse:
        record = self.session.get(IssuerRecord, issuer_id)
        if record is None:
            raise NotFoundError(f"Issuer '{issuer_id}' not found")
        return to_issuer_response(record)

    def update_issuer(self, issuer_id: str, payload: IssuerUpdate) -> IssuerResponse:
        record = self.session.get(IssuerRecord, issuer_id)
        if record is None:
            raise NotFoundError(f"Issuer '{issuer_id}' not found")

        fields = payload.model_fields_set
        if "source_id" in fields:
            self._ensure_source_exists(payload.source_id)
            record.source_id = payload.source_id
        if "name" in fields and payload.name is not None:
            record.name = payload.name
        if "legal_name" in fields:
            record.legal_name = payload.legal_name
        if "issuer_type" in fields and payload.issuer_type is not None:
            record.issuer_type = payload.issuer_type.value
        if "jurisdiction" in fields:
            record.jurisdiction = payload.jurisdiction
        if "website" in fields:
            record.website = payload.website
        if "description" in fields:
            record.description = payload.description
        if "identifiers" in fields and payload.identifiers is not None:
            record.identifiers = payload.identifiers
        if "status" in fields and payload.status is not None:
            record.status = payload.status.value
        if "metadata" in fields and payload.metadata is not None:
            record.extra_metadata = payload.metadata

        record.updated_at = utc_now()
        self.session.commit()
        self.session.refresh(record)
        return to_issuer_response(record)

    def list_issuers(
        self,
        *,
        q: str | None = None,
        issuer_type: str | None = None,
        jurisdiction: str | None = None,
        status: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> PaginatedResponse[IssuerResponse]:
        stmt = select(IssuerRecord)
        if q:
            pattern = f"%{q.strip()}%"
            stmt = stmt.where(
                or_(
                    IssuerRecord.id.ilike(pattern),
                    IssuerRecord.name.ilike(pattern),
                    IssuerRecord.legal_name.ilike(pattern),
                )
            )
        if issuer_type:
            stmt = stmt.where(IssuerRecord.issuer_type == issuer_type)
        if jurisdiction:
            stmt = stmt.where(IssuerRecord.jurisdiction == jurisdiction)
        if status:
            stmt = stmt.where(IssuerRecord.status == status)

        total = self.session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        rows = (
            self.session.scalars(
                stmt.order_by(IssuerRecord.created_at.desc(), IssuerRecord.id.asc())
                .limit(limit)
                .offset(offset)
            )
            .all()
        )
        return PaginatedResponse(
            items=[to_issuer_response(r) for r in rows],
            total=total,
            limit=limit,
            offset=offset,
            has_more=(offset + len(rows)) < total,
        )

    # --- Assets ---

    def create_asset(self, payload: AssetCreate) -> AssetResponse:
        asset_id = payload.id or _new_canonical_id("asset")
        if self.session.get(AssetRecord, asset_id) is not None:
            raise ConflictError(f"Asset '{asset_id}' already exists")
        self._ensure_issuer_exists(payload.issuer_id)
        self._ensure_source_exists(payload.source_id)

        now = utc_now()
        record = AssetRecord(
            id=asset_id,
            name=payload.name,
            asset_class=payload.asset_class.value,
            issuer_id=payload.issuer_id,
            description=payload.description,
            identifiers=payload.identifiers,
            status=payload.status.value,
            source_id=payload.source_id,
            extra_metadata=payload.metadata,
            created_at=now,
            updated_at=now,
        )
        self.session.add(record)
        self.session.commit()
        self.session.refresh(record)
        return to_asset_response(record)

    def get_asset(self, asset_id: str) -> AssetResponse:
        record = self.session.get(AssetRecord, asset_id)
        if record is None:
            raise NotFoundError(f"Asset '{asset_id}' not found")
        return to_asset_response(record)

    def update_asset(self, asset_id: str, payload: AssetUpdate) -> AssetResponse:
        record = self.session.get(AssetRecord, asset_id)
        if record is None:
            raise NotFoundError(f"Asset '{asset_id}' not found")

        fields = payload.model_fields_set
        if "issuer_id" in fields:
            self._ensure_issuer_exists(payload.issuer_id)
            record.issuer_id = payload.issuer_id
        if "source_id" in fields:
            self._ensure_source_exists(payload.source_id)
            record.source_id = payload.source_id
        if "name" in fields and payload.name is not None:
            record.name = payload.name
        if "asset_class" in fields and payload.asset_class is not None:
            record.asset_class = payload.asset_class.value
        if "description" in fields:
            record.description = payload.description
        if "identifiers" in fields and payload.identifiers is not None:
            record.identifiers = payload.identifiers
        if "status" in fields and payload.status is not None:
            record.status = payload.status.value
        if "metadata" in fields and payload.metadata is not None:
            record.extra_metadata = payload.metadata

        record.updated_at = utc_now()
        self.session.commit()
        self.session.refresh(record)
        return to_asset_response(record)

    def list_assets(
        self,
        *,
        q: str | None = None,
        asset_class: str | None = None,
        issuer_id: str | None = None,
        status: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> PaginatedResponse[AssetResponse]:
        stmt = select(AssetRecord)
        if q:
            pattern = f"%{q.strip()}%"
            stmt = stmt.where(
                or_(
                    AssetRecord.id.ilike(pattern),
                    AssetRecord.name.ilike(pattern),
                    AssetRecord.description.ilike(pattern),
                )
            )
        if asset_class:
            stmt = stmt.where(AssetRecord.asset_class == asset_class)
        if issuer_id:
            stmt = stmt.where(AssetRecord.issuer_id == issuer_id)
        if status:
            stmt = stmt.where(AssetRecord.status == status)

        total = self.session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        rows = (
            self.session.scalars(
                stmt.order_by(AssetRecord.created_at.desc(), AssetRecord.id.asc())
                .limit(limit)
                .offset(offset)
            )
            .all()
        )
        return PaginatedResponse(
            items=[to_asset_response(r) for r in rows],
            total=total,
            limit=limit,
            offset=offset,
            has_more=(offset + len(rows)) < total,
        )

    # --- Instruments & Underlying Asset Relationships ---

    def _load_instrument(self, instrument_id: str) -> InstrumentRecord:
        stmt = (
            select(InstrumentRecord)
            .options(
                selectinload(InstrumentRecord.asset_links).selectinload(
                    InstrumentAssetRecord.asset
                )
            )
            .where(InstrumentRecord.id == instrument_id)
        )
        record = self.session.scalar(stmt)
        if record is None:
            raise NotFoundError(f"Instrument '{instrument_id}' not found")
        return record

    def create_instrument(self, payload: InstrumentCreate) -> InstrumentResponse:
        instrument_id = payload.id or _new_canonical_id("instrument")
        if self.session.get(InstrumentRecord, instrument_id) is not None:
            raise ConflictError(f"Instrument '{instrument_id}' already exists")
        self._ensure_issuer_exists(payload.issuer_id, "Issuer")
        self._ensure_issuer_exists(payload.custodian_id, "Custodian")
        self._ensure_source_exists(payload.source_id)

        seen_asset_ids: set[str] = set()
        for link in payload.assets:
            if link.asset_id in seen_asset_ids:
                raise ValidationError(
                    f"Duplicate underlying asset '{link.asset_id}' in instrument definition"
                )
            seen_asset_ids.add(link.asset_id)
            self._ensure_asset_exists(link.asset_id)

        now = utc_now()
        record = InstrumentRecord(
            id=instrument_id,
            name=payload.name,
            kind=payload.kind.value,
            symbol=payload.symbol,
            issuer_id=payload.issuer_id,
            custodian_id=payload.custodian_id,
            description=payload.description,
            identifiers=payload.identifiers,
            status=payload.status.value,
            source_id=payload.source_id,
            extra_metadata=payload.metadata,
            created_at=now,
            updated_at=now,
        )
        self.session.add(record)
        for link in payload.assets:
            self.session.add(
                InstrumentAssetRecord(
                    instrument_id=instrument_id,
                    asset_id=link.asset_id,
                    relationship_role=link.relationship_role.value,
                    weight=link.weight,
                    notes=link.notes,
                    created_at=now,
                )
            )
        self.session.commit()
        return to_instrument_response(self._load_instrument(instrument_id))

    def get_instrument(self, instrument_id: str) -> InstrumentResponse:
        return to_instrument_response(self._load_instrument(instrument_id))

    def update_instrument(
        self, instrument_id: str, payload: InstrumentUpdate
    ) -> InstrumentResponse:
        record = self._load_instrument(instrument_id)
        fields = payload.model_fields_set
        if "issuer_id" in fields:
            self._ensure_issuer_exists(payload.issuer_id, "Issuer")
            record.issuer_id = payload.issuer_id
        if "custodian_id" in fields:
            self._ensure_issuer_exists(payload.custodian_id, "Custodian")
            record.custodian_id = payload.custodian_id
        if "source_id" in fields:
            self._ensure_source_exists(payload.source_id)
            record.source_id = payload.source_id
        if "name" in fields and payload.name is not None:
            record.name = payload.name
        if "kind" in fields and payload.kind is not None:
            record.kind = payload.kind.value
        if "symbol" in fields:
            record.symbol = payload.symbol
        if "description" in fields:
            record.description = payload.description
        if "identifiers" in fields and payload.identifiers is not None:
            record.identifiers = payload.identifiers
        if "status" in fields and payload.status is not None:
            record.status = payload.status.value
        if "metadata" in fields and payload.metadata is not None:
            record.extra_metadata = payload.metadata

        record.updated_at = utc_now()
        self.session.commit()
        return to_instrument_response(self._load_instrument(instrument_id))

    def list_instruments(
        self,
        *,
        q: str | None = None,
        kind: str | None = None,
        symbol: str | None = None,
        asset_id: str | None = None,
        issuer_id: str | None = None,
        status: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> PaginatedResponse[InstrumentResponse]:
        stmt = select(InstrumentRecord).options(
            selectinload(InstrumentRecord.asset_links).selectinload(InstrumentAssetRecord.asset)
        )
        if q:
            pattern = f"%{q.strip()}%"
            stmt = stmt.where(
                or_(
                    InstrumentRecord.id.ilike(pattern),
                    InstrumentRecord.name.ilike(pattern),
                    InstrumentRecord.symbol.ilike(pattern),
                )
            )
        if kind:
            stmt = stmt.where(InstrumentRecord.kind == kind)
        if symbol:
            stmt = stmt.where(InstrumentRecord.symbol == symbol)
        if issuer_id:
            stmt = stmt.where(InstrumentRecord.issuer_id == issuer_id)
        if status:
            stmt = stmt.where(InstrumentRecord.status == status)
        if asset_id:
            stmt = stmt.join(InstrumentAssetRecord).where(
                InstrumentAssetRecord.asset_id == asset_id
            )

        count_subq = stmt.with_only_columns(InstrumentRecord.id).distinct().subquery()
        total = self.session.scalar(select(func.count()).select_from(count_subq)) or 0
        rows = (
            self.session.scalars(
                stmt.order_by(InstrumentRecord.created_at.desc(), InstrumentRecord.id.asc())
                .limit(limit)
                .offset(offset)
            )
            .unique()
            .all()
        )
        return PaginatedResponse(
            items=[to_instrument_response(r) for r in rows],
            total=total,
            limit=limit,
            offset=offset,
            has_more=(offset + len(rows)) < total,
        )

    def link_instrument_asset(
        self, instrument_id: str, payload: InstrumentAssetLinkCreate
    ) -> InstrumentAssetLinkResponse:
        if self.session.get(InstrumentRecord, instrument_id) is None:
            raise NotFoundError(f"Instrument '{instrument_id}' not found")
        asset = self.session.get(AssetRecord, payload.asset_id)
        if asset is None:
            raise ReferenceNotFoundError(f"Asset '{payload.asset_id}' does not exist")

        existing = self.session.get(InstrumentAssetRecord, (instrument_id, payload.asset_id))
        if existing is not None:
            raise ConflictError(
                f"Instrument '{instrument_id}' is already linked to asset '{payload.asset_id}'"
            )

        link = InstrumentAssetRecord(
            instrument_id=instrument_id,
            asset_id=payload.asset_id,
            relationship_role=payload.relationship_role.value,
            weight=payload.weight,
            notes=payload.notes,
            created_at=utc_now(),
        )
        self.session.add(link)
        self.session.commit()
        self.session.refresh(link)
        link.asset = asset
        return to_instrument_asset_link_response(link)

    def list_instrument_assets(self, instrument_id: str) -> list[InstrumentAssetLinkResponse]:
        instrument = self._load_instrument(instrument_id)
        return [to_instrument_asset_link_response(link) for link in instrument.asset_links]

    def unlink_instrument_asset(self, instrument_id: str, asset_id: str) -> None:
        if self.session.get(InstrumentRecord, instrument_id) is None:
            raise NotFoundError(f"Instrument '{instrument_id}' not found")
        link = self.session.get(InstrumentAssetRecord, (instrument_id, asset_id))
        if link is None:
            raise NotFoundError(
                f"Relationship between instrument '{instrument_id}' and asset "
                f"'{asset_id}' not found"
            )
        self.session.delete(link)
        self.session.commit()

    # --- Venues ---

    def create_venue(self, payload: VenueCreate) -> VenueResponse:
        venue_id = payload.id or _new_canonical_id("venue")
        if self.session.get(VenueRecord, venue_id) is not None:
            raise ConflictError(f"Venue '{venue_id}' already exists")
        self._ensure_issuer_exists(payload.operator_issuer_id, "Operator issuer")
        self._ensure_source_exists(payload.source_id)

        now = utc_now()
        record = VenueRecord(
            id=venue_id,
            name=payload.name,
            venue_type=payload.venue_type,
            mic=payload.mic,
            jurisdiction=payload.jurisdiction,
            website=payload.website,
            timezone_name=payload.timezone,
            description=payload.description,
            operator_issuer_id=payload.operator_issuer_id,
            identifiers=payload.identifiers,
            status=payload.status.value,
            source_id=payload.source_id,
            extra_metadata=payload.metadata,
            created_at=now,
            updated_at=now,
        )
        self.session.add(record)
        self.session.commit()
        self.session.refresh(record)
        return to_venue_response(record)

    def get_venue(self, venue_id: str) -> VenueResponse:
        record = self.session.get(VenueRecord, venue_id)
        if record is None:
            raise NotFoundError(f"Venue '{venue_id}' not found")
        return to_venue_response(record)

    def update_venue(self, venue_id: str, payload: VenueUpdate) -> VenueResponse:
        record = self.session.get(VenueRecord, venue_id)
        if record is None:
            raise NotFoundError(f"Venue '{venue_id}' not found")

        fields = payload.model_fields_set
        if "operator_issuer_id" in fields:
            self._ensure_issuer_exists(payload.operator_issuer_id, "Operator issuer")
            record.operator_issuer_id = payload.operator_issuer_id
        if "source_id" in fields:
            self._ensure_source_exists(payload.source_id)
            record.source_id = payload.source_id
        if "name" in fields and payload.name is not None:
            record.name = payload.name
        if "venue_type" in fields and payload.venue_type is not None:
            record.venue_type = payload.venue_type
        if "mic" in fields:
            record.mic = payload.mic
        if "jurisdiction" in fields:
            record.jurisdiction = payload.jurisdiction
        if "website" in fields:
            record.website = payload.website
        if "timezone" in fields:
            record.timezone_name = payload.timezone
        if "description" in fields:
            record.description = payload.description
        if "identifiers" in fields and payload.identifiers is not None:
            record.identifiers = payload.identifiers
        if "status" in fields and payload.status is not None:
            record.status = payload.status.value
        if "metadata" in fields and payload.metadata is not None:
            record.extra_metadata = payload.metadata

        record.updated_at = utc_now()
        self.session.commit()
        self.session.refresh(record)
        return to_venue_response(record)

    def list_venues(
        self,
        *,
        q: str | None = None,
        venue_type: str | None = None,
        jurisdiction: str | None = None,
        mic: str | None = None,
        status: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> PaginatedResponse[VenueResponse]:
        stmt = select(VenueRecord)
        if q:
            pattern = f"%{q.strip()}%"
            stmt = stmt.where(
                or_(
                    VenueRecord.id.ilike(pattern),
                    VenueRecord.name.ilike(pattern),
                    VenueRecord.mic.ilike(pattern),
                )
            )
        if venue_type:
            stmt = stmt.where(VenueRecord.venue_type == venue_type)
        if jurisdiction:
            stmt = stmt.where(VenueRecord.jurisdiction == jurisdiction)
        if mic:
            stmt = stmt.where(VenueRecord.mic == mic)
        if status:
            stmt = stmt.where(VenueRecord.status == status)

        total = self.session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        rows = (
            self.session.scalars(
                stmt.order_by(VenueRecord.created_at.desc(), VenueRecord.id.asc())
                .limit(limit)
                .offset(offset)
            )
            .all()
        )
        return PaginatedResponse(
            items=[to_venue_response(r) for r in rows],
            total=total,
            limit=limit,
            offset=offset,
            has_more=(offset + len(rows)) < total,
        )

    # --- Markets ---

    def create_market(self, payload: MarketCreate) -> MarketResponse:
        market_id = payload.id or _new_canonical_id("market")
        if self.session.get(MarketRecord, market_id) is not None:
            raise ConflictError(f"Market '{market_id}' already exists")
        if self.session.get(InstrumentRecord, payload.instrument_id) is None:
            raise ReferenceNotFoundError(f"Instrument '{payload.instrument_id}' does not exist")
        if self.session.get(VenueRecord, payload.venue_id) is None:
            raise ReferenceNotFoundError(f"Venue '{payload.venue_id}' does not exist")
        self._ensure_asset_exists(payload.quote_asset_id, "Quote asset")
        self._ensure_source_exists(payload.source_id)

        duplicate = self.session.scalar(
            select(MarketRecord).where(
                MarketRecord.instrument_id == payload.instrument_id,
                MarketRecord.venue_id == payload.venue_id,
                MarketRecord.quote_currency == payload.quote_currency,
                MarketRecord.market_type == payload.market_type,
            )
        )
        if duplicate is not None:
            raise ConflictError(
                f"Market already exists for instrument '{payload.instrument_id}' on venue "
                f"'{payload.venue_id}' quoted in '{payload.quote_currency}' ({payload.market_type})"
            )

        now = utc_now()
        record = MarketRecord(
            id=market_id,
            instrument_id=payload.instrument_id,
            venue_id=payload.venue_id,
            quote_currency=payload.quote_currency,
            quote_asset_id=payload.quote_asset_id,
            venue_symbol=payload.venue_symbol,
            market_type=payload.market_type,
            status=payload.status.value,
            source_id=payload.source_id,
            extra_metadata=payload.metadata,
            created_at=now,
            updated_at=now,
        )
        self.session.add(record)
        self.session.commit()
        self.session.refresh(record)
        return to_market_response(record)

    def get_market(self, market_id: str) -> MarketResponse:
        record = self.session.get(MarketRecord, market_id)
        if record is None:
            raise NotFoundError(f"Market '{market_id}' not found")
        return to_market_response(record)

    def update_market(self, market_id: str, payload: MarketUpdate) -> MarketResponse:
        record = self.session.get(MarketRecord, market_id)
        if record is None:
            raise NotFoundError(f"Market '{market_id}' not found")

        fields = payload.model_fields_set
        if "quote_asset_id" in fields:
            self._ensure_asset_exists(payload.quote_asset_id, "Quote asset")
            record.quote_asset_id = payload.quote_asset_id
        if "source_id" in fields:
            self._ensure_source_exists(payload.source_id)
            record.source_id = payload.source_id
        if "quote_currency" in fields and payload.quote_currency is not None:
            record.quote_currency = payload.quote_currency
        if "venue_symbol" in fields:
            record.venue_symbol = payload.venue_symbol
        if "market_type" in fields and payload.market_type is not None:
            record.market_type = payload.market_type
        if "status" in fields and payload.status is not None:
            record.status = payload.status.value
        if "metadata" in fields and payload.metadata is not None:
            record.extra_metadata = payload.metadata

        record.updated_at = utc_now()
        self.session.commit()
        self.session.refresh(record)
        return to_market_response(record)

    def list_markets(
        self,
        *,
        q: str | None = None,
        instrument_id: str | None = None,
        venue_id: str | None = None,
        asset_id: str | None = None,
        quote_currency: str | None = None,
        market_type: str | None = None,
        status: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> PaginatedResponse[MarketResponse]:
        stmt = select(MarketRecord)
        if q:
            pattern = f"%{q.strip()}%"
            stmt = stmt.where(
                or_(
                    MarketRecord.id.ilike(pattern),
                    MarketRecord.venue_symbol.ilike(pattern),
                    MarketRecord.quote_currency.ilike(pattern),
                )
            )
        if instrument_id:
            stmt = stmt.where(MarketRecord.instrument_id == instrument_id)
        if venue_id:
            stmt = stmt.where(MarketRecord.venue_id == venue_id)
        if asset_id:
            stmt = stmt.join(
                InstrumentAssetRecord,
                MarketRecord.instrument_id == InstrumentAssetRecord.instrument_id,
            ).where(InstrumentAssetRecord.asset_id == asset_id)
        if quote_currency:
            stmt = stmt.where(MarketRecord.quote_currency == quote_currency)
        if market_type:
            stmt = stmt.where(MarketRecord.market_type == market_type)
        if status:
            stmt = stmt.where(MarketRecord.status == status)

        count_subq = stmt.with_only_columns(MarketRecord.id).distinct().subquery()
        total = self.session.scalar(select(func.count()).select_from(count_subq)) or 0
        rows = (
            self.session.scalars(
                stmt.order_by(MarketRecord.created_at.desc(), MarketRecord.id.asc())
                .limit(limit)
                .offset(offset)
            )
            .unique()
            .all()
        )
        return PaginatedResponse(
            items=[to_market_response(r) for r in rows],
            total=total,
            limit=limit,
            offset=offset,
            has_more=(offset + len(rows)) < total,
        )

    # --- Cross-Registry Search ---

    def search_registry(
        self,
        *,
        q: str,
        entity_types: list[str] | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> PaginatedResponse[SearchHit]:
        query = q.strip()
        if not query:
            raise ValidationError("Search query 'q' must not be empty")

        allowed = {"asset", "instrument", "issuer", "venue", "market", "source", "event"}
        selected = set(entity_types) if entity_types else allowed
        invalid = selected - allowed
        if invalid:
            raise ValidationError(
                f"Unsupported entity_types: {', '.join(sorted(invalid))}. "
                f"Allowed values: {', '.join(sorted(allowed))}"
            )

        pattern = f"%{query}%"
        hits: list[SearchHit] = []

        if "asset" in selected:
            for row in self.session.scalars(
                select(AssetRecord).where(
                    or_(
                        AssetRecord.id.ilike(pattern),
                        AssetRecord.name.ilike(pattern),
                        AssetRecord.description.ilike(pattern),
                    )
                )
            ):
                hits.append(
                    SearchHit(
                        entity_type="asset",
                        id=row.id,
                        name=row.name,
                        subtitle=row.asset_class,
                        status=row.status,
                        updated_at=row.updated_at,
                    )
                )

        if "instrument" in selected:
            for row in self.session.scalars(
                select(InstrumentRecord).where(
                    or_(
                        InstrumentRecord.id.ilike(pattern),
                        InstrumentRecord.name.ilike(pattern),
                        InstrumentRecord.symbol.ilike(pattern),
                    )
                )
            ):
                subtitle = f"{row.kind} ({row.symbol})" if row.symbol else row.kind
                hits.append(
                    SearchHit(
                        entity_type="instrument",
                        id=row.id,
                        name=row.name,
                        subtitle=subtitle,
                        status=row.status,
                        updated_at=row.updated_at,
                    )
                )

        if "issuer" in selected:
            for row in self.session.scalars(
                select(IssuerRecord).where(
                    or_(
                        IssuerRecord.id.ilike(pattern),
                        IssuerRecord.name.ilike(pattern),
                        IssuerRecord.legal_name.ilike(pattern),
                    )
                )
            ):
                hits.append(
                    SearchHit(
                        entity_type="issuer",
                        id=row.id,
                        name=row.name,
                        subtitle=row.issuer_type,
                        status=row.status,
                        updated_at=row.updated_at,
                    )
                )

        if "venue" in selected:
            for row in self.session.scalars(
                select(VenueRecord).where(
                    or_(
                        VenueRecord.id.ilike(pattern),
                        VenueRecord.name.ilike(pattern),
                        VenueRecord.mic.ilike(pattern),
                    )
                )
            ):
                subtitle = f"{row.venue_type} ({row.mic})" if row.mic else row.venue_type
                hits.append(
                    SearchHit(
                        entity_type="venue",
                        id=row.id,
                        name=row.name,
                        subtitle=subtitle,
                        status=row.status,
                        updated_at=row.updated_at,
                    )
                )

        if "market" in selected:
            for row in self.session.scalars(
                select(MarketRecord).where(
                    or_(
                        MarketRecord.id.ilike(pattern),
                        MarketRecord.venue_symbol.ilike(pattern),
                        MarketRecord.quote_currency.ilike(pattern),
                    )
                )
            ):
                label = row.venue_symbol or row.id
                hits.append(
                    SearchHit(
                        entity_type="market",
                        id=row.id,
                        name=label,
                        subtitle=f"{row.market_type} / {row.quote_currency}",
                        status=row.status,
                        updated_at=row.updated_at,
                    )
                )

        if "source" in selected:
            for row in self.session.scalars(
                select(DataSourceRecord).where(
                    or_(
                        DataSourceRecord.id.ilike(pattern),
                        DataSourceRecord.name.ilike(pattern),
                        DataSourceRecord.publisher.ilike(pattern),
                    )
                )
            ):
                hits.append(
                    SearchHit(
                        entity_type="source",
                        id=row.id,
                        name=row.name,
                        subtitle=row.source_type,
                        status="active" if row.is_active else "inactive",
                        updated_at=row.updated_at,
                    )
                )

        if "event" in selected:
            for row in self.session.scalars(
                select(EventRecord).where(
                    or_(
                        EventRecord.id.ilike(pattern),
                        EventRecord.title.ilike(pattern),
                        EventRecord.summary.ilike(pattern),
                        EventRecord.category.ilike(pattern),
                    )
                )
            ):
                hits.append(
                    SearchHit(
                        entity_type="event",
                        id=row.id,
                        name=row.title,
                        subtitle=row.category,
                        status=row.evidence_status,
                        updated_at=row.updated_at,
                    )
                )

        hits.sort(key=lambda hit: (hit.entity_type, hit.id))
        total = len(hits)
        page = hits[offset : offset + limit]
        return PaginatedResponse(
            items=page,
            total=total,
            limit=limit,
            offset=offset,
            has_more=(offset + len(page)) < total,
        )
