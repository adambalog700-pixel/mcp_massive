from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from agent_orchestrator.research import EvidenceType, ResearchEvidence
from agent_orchestrator.storage import (
    DuplicateEvidence,
    EvidenceConflict,
    OrderIntentRepository,
)


NOW = datetime(2026, 12, 30, 19, 0, tzinfo=timezone.utc)


def make_evidence(
    evidence_id="evidence-1",
    *,
    retrieved_at=NOW,
    observed_at=NOW - timedelta(minutes=1),
    evidence_type=EvidenceType.MARKET_OBSERVATION,
    category="liquidity",
    tags=("options", "spy"),
    source_id="alpaca-options",
    ttl=3600,
    finding="Displayed spread remained below the research threshold.",
    confidence=Decimal("0.82"),
):
    return ResearchEvidence(
        evidence_id=evidence_id,
        evidence_type=evidence_type,
        provider="alpaca",
        source_id=source_id,
        source_reference="https://data.example.test/spy",
        retrieved_at=retrieved_at,
        observed_at=observed_at,
        underlying="SPY",
        instrument="SPY270129C00729000",
        category=category,
        tags=tags,
        finding=finding,
        confidence=confidence,
        uncertainty="Indicative quotes are not consolidated NBBO.",
        supporting_evidence_ids=("evidence-supporting",),
        contradictory_evidence_ids=("evidence-contradicting",),
        freshness_ttl_seconds=ttl,
        agent_id="liquidity-research-agent",
        agent_version="0.1.0",
        related_proposal_ids=("proposal-1",),
        related_decision_ids=("decision-1",),
        related_trade_ids=(),
    )


def test_evidence_preserves_provenance_type_uncertainty_and_links():
    evidence = make_evidence(evidence_type=EvidenceType.AGENT_INTERPRETATION)

    assert evidence.evidence_type is EvidenceType.AGENT_INTERPRETATION
    assert evidence.provider == "alpaca"
    assert evidence.source_reference.startswith("https://")
    assert evidence.is_fresh(as_of=NOW) is True
    assert evidence.expires_at == NOW + timedelta(seconds=3600)
    assert evidence.as_dict()["related_proposal_ids"] == ["proposal-1"]


def test_missing_and_malformed_evidence_is_rejected():
    with pytest.raises(ValueError, match="finding is required"):
        make_evidence(finding="")
    with pytest.raises(ValueError, match="confidence must be between 0 and 1"):
        make_evidence(confidence=Decimal("1.1"))
    with pytest.raises(ValueError, match="timezone-aware"):
        make_evidence(retrieved_at=datetime(2026, 12, 30, 19, 0))
    with pytest.raises(ValueError, match="malformed research evidence payload"):
        ResearchEvidence.from_dict({"evidence_id": "missing-fields"})


def test_evidence_repository_is_idempotent_and_detects_duplicates(tmp_path):
    repository = OrderIntentRepository(tmp_path / "journal.sqlite3")
    evidence = make_evidence()

    first = repository.append_evidence(evidence)
    retry = repository.append_evidence(evidence)

    assert retry == first
    with pytest.raises(DuplicateEvidence):
        repository.append_evidence(replace(evidence, evidence_id="different-id"))
    with pytest.raises(EvidenceConflict):
        repository.append_evidence(replace(evidence, finding="Changed finding"))


def test_evidence_search_filters_by_identity_tags_source_time_and_freshness(tmp_path):
    repository = OrderIntentRepository(tmp_path / "journal.sqlite3")
    fresh = make_evidence()
    stale = make_evidence(
        "evidence-stale",
        retrieved_at=NOW - timedelta(hours=2),
        observed_at=NOW - timedelta(hours=2),
        ttl=60,
    )
    other = make_evidence(
        "evidence-other",
        category="catalyst",
        tags=("news", "spy"),
        source_id="news-provider",
        observed_at=NOW - timedelta(days=2),
    )
    newest_nonmatching = make_evidence(
        "evidence-newest-nonmatching",
        tags=("other",),
        observed_at=NOW + timedelta(minutes=1),
    )
    repository.append_evidence(fresh)
    repository.append_evidence(stale)
    repository.append_evidence(other)
    repository.append_evidence(newest_nonmatching)

    results = repository.search_evidence(
        underlying="SPY",
        category="liquidity",
        tags=("options",),
        source_id="alpaca-options",
        start_time=NOW - timedelta(hours=1),
        as_of=NOW,
        fresh_only=True,
        limit=1,
    )

    assert [item.evidence_id for item in results] == ["evidence-1"]


def test_evidence_search_rejects_invalid_time_range_and_naive_as_of(tmp_path):
    repository = OrderIntentRepository(tmp_path / "journal.sqlite3")
    with pytest.raises(ValueError, match="start_time must be <= end_time"):
        repository.search_evidence(start_time=NOW, end_time=NOW - timedelta(seconds=1))
    with pytest.raises(ValueError, match="as_of must be timezone-aware"):
        repository.search_evidence(as_of=datetime(2026, 12, 30, 19, 0), fresh_only=True)
