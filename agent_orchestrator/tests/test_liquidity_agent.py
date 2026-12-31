from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from agent_orchestrator.alpaca import (
    AlpacaIndicativeOptionQuote,
    AlpacaOptionChainSnapshot,
    AlpacaOptionContract,
)
from agent_orchestrator.liquidity import LiquidityPolicy
from agent_orchestrator.liquidity_agent import LiquidityEvidenceAgent, is_research_agent
from agent_orchestrator.market_data import normalize_alpaca_snapshot
from agent_orchestrator.research_agents import ResearchRequest


NOW = datetime(2026, 12, 30, 19, 0, tzinfo=timezone.utc)
SYMBOL = "SPY270129C00729000"


def make_batch():
    snapshot = AlpacaOptionChainSnapshot(
        underlying="SPY",
        feed="indicative",
        observed_at=NOW,
        request_id="alpaca-request-1",
        underlying_midpoint=Decimal("729"),
        underlying_quote_timestamp="2026-12-30T18:59:59Z",
        contracts=(
            AlpacaOptionContract(
                symbol=SYMBOL,
                option_type="call",
                expiration_date=date(2027, 1, 29),
                strike_price=Decimal("729"),
                tradable=True,
                open_interest=725,
                open_interest_date=date(2026, 12, 29),
            ),
        ),
        quotes=(
            AlpacaIndicativeOptionQuote(
                contract_symbol=SYMBOL,
                bid=Decimal("1.20"),
                ask=Decimal("1.30"),
                bid_size=5,
                ask_size=7,
                quote_timestamp="2026-12-30T18:59:58Z",
            ),
        ),
    )
    return normalize_alpaca_snapshot(snapshot, now=NOW)


def test_liquidity_agent_emits_non_executable_evidence_only():
    agent = LiquidityEvidenceAgent(
        make_batch(), LiquidityPolicy(min_open_interest=500, max_open_interest_age_days=5)
    )
    request = ResearchRequest(
        "research-request-1", "SPY", NOW, instrument=SYMBOL, categories=("liquidity",)
    )

    records = agent.collect(request)

    assert len(records) == 1
    record = records[0]
    assert record.evidence_id == f"research-request-1:{SYMBOL}:liquidity"
    assert record.provider == "alpaca"
    assert record.source_id == "alpaca-request-1"
    assert record.observed_at == NOW - timedelta(seconds=2)
    assert "eligible=True" in record.finding
    assert "Indicative" in record.uncertainty
    assert record.freshness_ttl_seconds == 5 * 86400
    assert is_research_agent(agent) is True
    assert not hasattr(agent, "evaluate_proposal")
    assert not hasattr(agent, "submit_order")


def test_liquidity_agent_rejects_mismatched_request():
    agent = LiquidityEvidenceAgent(
        make_batch(), LiquidityPolicy(min_open_interest=500, max_open_interest_age_days=5)
    )
    request = ResearchRequest("research-request-1", "QQQ", NOW)

    try:
        agent.collect(request)
    except ValueError as exc:
        assert "underlying" in str(exc)
    else:
        raise AssertionError("mismatched research request was accepted")
