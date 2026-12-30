from dataclasses import replace
from datetime import datetime, timezone

import pytest

from agent_orchestrator.research import EvidenceType
from agent_orchestrator.research_agents import (
    ResearchRequest,
    validate_evidence_batch,
)

from test_research import NOW, make_evidence


def test_research_request_requires_aware_time():
    with pytest.raises(ValueError, match="timezone-aware"):
        ResearchRequest("request-1", "SPY", datetime(2026, 12, 30, 19, 0))


def test_research_agent_batch_is_scoped_and_identity_bound():
    request = ResearchRequest(
        "request-1", "SPY", NOW, instrument="SPY270129C00729000", categories=("liquidity",)
    )
    evidence = make_evidence(evidence_type=EvidenceType.HISTORICAL_FACT)

    assert validate_evidence_batch(
        request, (evidence,), agent_id="liquidity-research-agent", agent_version="0.1.0"
    ) == (evidence,)

    with pytest.raises(ValueError, match="underlying"):
        validate_evidence_batch(
            request,
            (replace(evidence, underlying="QQQ"),),
            agent_id="liquidity-research-agent",
            agent_version="0.1.0",
        )
    with pytest.raises(ValueError, match="agent identity"):
        validate_evidence_batch(
            request,
            (replace(evidence, agent_version="0.2.0"),),
            agent_id="liquidity-research-agent",
            agent_version="0.1.0",
        )


def test_research_agent_batch_rejects_empty_or_duplicate_ids():
    request = ResearchRequest("request-1", "SPY", NOW)
    evidence = make_evidence()
    with pytest.raises(ValueError, match="at least one"):
        validate_evidence_batch(
            request, (), agent_id="agent", agent_version="1"
        )
    with pytest.raises(ValueError, match="duplicate evidence IDs"):
        validate_evidence_batch(
            request,
            (evidence, evidence),
            agent_id="liquidity-research-agent",
            agent_version="0.1.0",
        )
