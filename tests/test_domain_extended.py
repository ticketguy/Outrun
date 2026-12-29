"""Tests for expanded domain primitives (Issuer, DataSource, epistemic vocabularies)."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

import pytest

from outrun import (
    DataSource,
    EvidenceStatus,
    InformationKind,
    Issuer,
    IssuerType,
    Observation,
    ReliabilityTier,
    SourceType,
    SubjectType,
)


def test_issuer_and_data_source_validation() -> None:
    issuer = Issuer(
        id="issuer:nvidia-corp",
        name="NVIDIA Corporation",
        issuer_type=IssuerType.CORPORATION,
        jurisdiction="US",
    )
    assert issuer.issuer_type == IssuerType.CORPORATION

    with pytest.raises(ValueError, match="issuer id"):
        Issuer(id="   ", name="Blank")

    source = DataSource(
        id="source:onchain-eth",
        name="Ethereum RPC",
        source_type=SourceType.ON_CHAIN,
        reliability_tier=ReliabilityTier.PRIMARY_AUTHORITATIVE,
    )
    assert source.source_type == SourceType.ON_CHAIN

    with pytest.raises(ValueError, match="source name"):
        DataSource(id="source:bad", name="", source_type=SourceType.OTHER)


def test_observation_supports_epistemic_and_subject_metadata() -> None:
    obs = Observation(
        id="observation:2",
        subject_id="market:nvda:nasdaq",
        subject_type=SubjectType.MARKET,
        metric="last_price",
        value=Decimal("145.25"),
        source_id="source:fixture",
        observed_at=datetime(2026, 1, 15, 15, 30, tzinfo=timezone.utc),
        received_at=datetime(2026, 1, 15, 15, 30, 1, tzinfo=timezone.utc),
        unit="USD",
        evidence_status=EvidenceStatus.INDEPENDENTLY_VERIFIED.value,
        information_kind=InformationKind.ESTIMATE,
    )
    assert obs.subject_type == SubjectType.MARKET
    assert obs.information_kind == InformationKind.ESTIMATE
    assert obs.evidence_status == "independently_verified"
