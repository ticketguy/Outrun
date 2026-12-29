"""Natural-language intelligence query, anomaly detection, and event-analysis endpoints."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from outrun.api.dependencies import PaginationParams, get_db, get_pagination
from outrun.db.models import IntelligenceAnalysisRecord
from outrun.errors import NotFoundError
from outrun.intelligence import (
    EventIntelligencePipeline,
    IntelligenceQueryEngine,
    MarketAnalyticsEngine,
)
from outrun.schemas import NonEmptyStr, PaginatedResponse

router = APIRouter(prefix="/intelligence", tags=["intelligence"])


class IntelligenceQueryRequest(BaseModel):
    question: NonEmptyStr = Field(
        ...,
        examples=[
            "What happened in global markets today?",
            "What is happening with gold?",
            "Why is Bitcoin moving?",
            "Which assets are showing unusual activity?",
            "What could the latest economic event affect?",
            "Why is NVIDIA moving?",
        ],
    )
    event_id: str | None = Field(
        default=None,
        description="Optional canonical event ID to focus an event-impact query.",
    )


class AnalysisRecordResponse(BaseModel):
    id: str
    analysis_type: str
    subject_type: str | None
    subject_id: str | None
    trigger_event_id: str | None
    question: str | None
    summary: str
    epistemic_status: str
    confidence: Decimal
    verified_facts: list[dict[str, Any]]
    hypotheses: list[dict[str, Any]]
    uncertainties: list[str]
    source_ids: list[str]
    reasoning_trace: dict[str, Any]
    created_at: datetime


def _to_analysis_response(rec: IntelligenceAnalysisRecord) -> AnalysisRecordResponse:
    return AnalysisRecordResponse(
        id=rec.id,
        analysis_type=rec.analysis_type,
        subject_type=rec.subject_type,
        subject_id=rec.subject_id,
        trigger_event_id=rec.trigger_event_id,
        question=rec.question,
        summary=rec.summary,
        epistemic_status=rec.epistemic_status,
        confidence=rec.confidence,
        verified_facts=rec.verified_facts or [],
        hypotheses=rec.hypotheses or [],
        uncertainties=rec.uncertainties or [],
        source_ids=rec.source_ids or [],
        reasoning_trace=rec.reasoning_trace or {},
        created_at=rec.created_at,
    )


@router.post(
    "/query",
    summary="Ask Outrun a natural-language financial intelligence question",
)
def query_intelligence(
    payload: IntelligenceQueryRequest,
    session: Session = Depends(get_db),
) -> dict[str, Any]:
    engine = IntelligenceQueryEngine(session)
    return engine.answer(payload.question, event_id=payload.event_id, persist=True)


@router.get(
    "/anomalies",
    summary=(
        "Inspect live market snapshots, unusual activity, cross-venue spreads, and macro yields"
    ),
)
def get_market_anomalies(
    pct_move_threshold: float = Query(default=1.5, ge=0.1, le=50.0),
    zscore_threshold: float = Query(default=2.0, ge=0.5, le=10.0),
    include_test_fixtures: bool = Query(default=False),
    session: Session = Depends(get_db),
) -> dict[str, Any]:
    analytics = MarketAnalyticsEngine(session)
    snapshots = [
        s.to_dict()
        for s in analytics.compute_market_snapshots(include_test_fixtures=include_test_fixtures)
    ]
    report = analytics.detect_unusual_activity(
        pct_move_threshold=pct_move_threshold,
        zscore_threshold=zscore_threshold,
        include_test_fixtures=include_test_fixtures,
    )
    return {**report, "snapshots": snapshots}


@router.post(
    "/events/{event_id}/analyze",
    summary="Run the event-to-market intelligence pipeline on a recorded event",
)
def analyze_event(
    event_id: str,
    session: Session = Depends(get_db),
) -> dict[str, Any]:
    pipeline = EventIntelligencePipeline(session)
    return pipeline.process_event(event_id)


@router.get(
    "/analyses",
    response_model=PaginatedResponse[AnalysisRecordResponse],
    summary="List persisted traceable intelligence analyses",
)
def list_analyses(
    analysis_type: str | None = Query(default=None),
    subject_id: str | None = Query(default=None),
    pagination: PaginationParams = Depends(get_pagination),
    session: Session = Depends(get_db),
) -> PaginatedResponse[AnalysisRecordResponse]:
    stmt = select(IntelligenceAnalysisRecord)
    if analysis_type:
        stmt = stmt.where(IntelligenceAnalysisRecord.analysis_type == analysis_type)
    if subject_id:
        stmt = stmt.where(IntelligenceAnalysisRecord.subject_id == subject_id)
    total = session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = session.scalars(
        stmt.order_by(IntelligenceAnalysisRecord.created_at.desc())
        .limit(pagination.limit)
        .offset(pagination.offset)
    ).all()
    return PaginatedResponse(
        items=[_to_analysis_response(r) for r in rows],
        total=total,
        limit=pagination.limit,
        offset=pagination.offset,
        has_more=(pagination.offset + len(rows)) < total,
    )


@router.get(
    "/analyses/{analysis_id}",
    response_model=AnalysisRecordResponse,
    summary="Retrieve a single intelligence analysis with its full reasoning trace",
)
def get_analysis(
    analysis_id: str,
    session: Session = Depends(get_db),
) -> AnalysisRecordResponse:
    rec = session.get(IntelligenceAnalysisRecord, analysis_id)
    if rec is None:
        raise NotFoundError(f"Intelligence analysis '{analysis_id}' not found")
    return _to_analysis_response(rec)
