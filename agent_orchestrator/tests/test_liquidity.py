from dataclasses import replace
from datetime import date, datetime, timezone
from decimal import Decimal

from agent_orchestrator.alpaca import (
    AlpacaIndicativeOptionQuote,
    AlpacaOptionChainSnapshot,
    AlpacaOptionContract,
)
from agent_orchestrator.liquidity import (
    LiquidityPolicy,
    evaluate_contract_liquidity,
    evaluate_liquidity,
)
from agent_orchestrator.market_data import normalize_alpaca_snapshot


AS_OF = date(2026, 12, 30)
NOW = datetime(2026, 12, 30, 19, 0, tzinfo=timezone.utc)
POLICY = LiquidityPolicy(min_open_interest=500, max_open_interest_age_days=4)


def make_batch(
    *,
    open_interest=725,
    open_interest_date=date(2026, 12, 28),
    quality_passed=True,
    missing_snapshot_symbols=(),
):
    symbol = "SPY270129C00729000"
    contract = AlpacaOptionContract(
        symbol=symbol,
        option_type="call",
        expiration_date=date(2027, 1, 29),
        strike_price=Decimal("729"),
        tradable=True,
        open_interest=open_interest,
        open_interest_date=open_interest_date,
    )
    quote = AlpacaIndicativeOptionQuote(
        contract_symbol=symbol,
        bid=Decimal("1.20"),
        ask=Decimal("1.30"),
        bid_size=5,
        ask_size=7,
        quote_timestamp="2026-12-30T18:59:58Z",
    )
    snapshot = AlpacaOptionChainSnapshot(
        underlying="SPY",
        feed="indicative",
        observed_at=NOW,
        quotes=(quote,),
        request_id="liquidity-test",
        contracts=(contract,),
    )
    batch = normalize_alpaca_snapshot(snapshot, now=NOW)
    if quality_passed:
        return replace(
            batch,
            missing_snapshot_symbols=missing_snapshot_symbols,
        )
    bad_quote = replace(batch.quotes[0], quote_quality_passed=False,
                        quality_issues=("test_quality_failure",))
    return replace(
        batch,
        quotes=(bad_quote,),
        missing_snapshot_symbols=missing_snapshot_symbols,
    )


def test_two_day_old_open_interest_passes_four_calendar_day_policy():
    batch = make_batch()
    result = evaluate_liquidity(batch, POLICY, as_of=AS_OF)

    assert result.passed is True
    assert result.eligible_count == 1
    assert result.decisions[0].open_interest_age_days == 2


def test_open_interest_below_existing_500_threshold_is_rejected():
    batch = make_batch(open_interest=43)
    result = evaluate_liquidity(batch, POLICY, as_of=AS_OF)

    assert result.passed is False
    assert result.decisions[0].reasons == ("open_interest_below_minimum",)


def test_missing_open_interest_is_rejected_without_estimation():
    batch = make_batch(open_interest=None, open_interest_date=None)
    decision = evaluate_liquidity(batch, POLICY, as_of=AS_OF).decisions[0]

    assert decision.eligible is False
    assert "open_interest_missing" in decision.reasons
    assert "open_interest_date_missing" in decision.reasons


def test_open_interest_older_than_policy_is_rejected():
    batch = make_batch(open_interest_date=date(2026, 12, 24))
    decision = evaluate_liquidity(batch, POLICY, as_of=AS_OF).decisions[0]

    assert decision.open_interest_age_days == 6
    assert "open_interest_stale" in decision.reasons


def test_future_open_interest_date_is_rejected():
    batch = make_batch(open_interest_date=date(2026, 12, 31))
    decision = evaluate_liquidity(batch, POLICY, as_of=AS_OF).decisions[0]

    assert decision.open_interest_age_days == -1
    assert "open_interest_date_in_future" in decision.reasons


def test_quote_quality_failure_blocks_liquidity_screen():
    batch = make_batch(quality_passed=False)
    decision = evaluate_liquidity(batch, POLICY, as_of=AS_OF).decisions[0]

    assert "quote_quality_failed" in decision.reasons
    assert decision.eligible is False


def test_incomplete_snapshot_batch_cannot_pass_overall_screen():
    batch = make_batch(missing_snapshot_symbols=("SPY270129P00729000",))
    result = evaluate_liquidity(batch, POLICY, as_of=AS_OF)

    assert result.eligible_count == 1
    assert result.batch_complete is False
    assert result.passed is False


def test_open_interest_age_boundary_is_inclusive():
    fresh = make_batch(open_interest_date=date(2026, 12, 26))
    stale = make_batch(open_interest_date=date(2026, 12, 25))

    fresh_decision = evaluate_liquidity(fresh, POLICY, as_of=AS_OF).decisions[0]
    stale_decision = evaluate_liquidity(stale, POLICY, as_of=AS_OF).decisions[0]

    assert fresh_decision.eligible is True
    assert fresh_decision.open_interest_age_days == 4
    assert "open_interest_stale" in stale_decision.reasons


def test_empty_batch_does_not_pass():
    batch = make_batch()
    empty_batch = replace(batch, quotes=())
    result = evaluate_liquidity(empty_batch, POLICY, as_of=AS_OF)

    assert result.passed is False
    assert result.eligible_count == 0


def test_invalid_liquidity_policy_is_rejected():
    import pytest

    with pytest.raises(ValueError):
        LiquidityPolicy(min_open_interest=-1, max_open_interest_age_days=4)
    with pytest.raises(ValueError):
        LiquidityPolicy(min_open_interest=500, max_open_interest_age_days=-1)
