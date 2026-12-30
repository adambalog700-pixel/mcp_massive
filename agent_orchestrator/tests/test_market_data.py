from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest

from agent_orchestrator.alpaca import (
    AlpacaIndicativeOptionQuote,
    AlpacaOptionChainSnapshot,
    AlpacaOptionContract,
)
from agent_orchestrator.market_data import (
    MarketDataQualityPolicy,
    normalize_alpaca_snapshot,
)


def make_snapshot(
    now,
    *,
    bid=Decimal("1.20"),
    ask=Decimal("1.30"),
    quote_timestamp=None,
    symbols=("SPY270129C00729000",),
):
    contracts = tuple(
        AlpacaOptionContract(
            symbol=symbol,
            option_type="call",
            expiration_date=date(2027, 1, 29),
            strike_price=Decimal("729"),
            tradable=True,
            open_interest=725,
            open_interest_date=date(2026, 12, 29),
        )
        for symbol in symbols
    )
    quotes = tuple(
        AlpacaIndicativeOptionQuote(
            contract_symbol=symbol,
            bid=bid,
            ask=ask,
            bid_size=5,
            ask_size=7,
            quote_timestamp=(
                quote_timestamp
                or (now - timedelta(seconds=2)).isoformat().replace("+00:00", "Z")
            ),
        )
        for symbol in symbols
    )
    return AlpacaOptionChainSnapshot(
        underlying="SPY",
        feed="indicative",
        observed_at=now,
        quotes=quotes,
        request_id="test-request",
        underlying_midpoint=Decimal("729"),
        underlying_quote_timestamp=now.isoformat().replace("+00:00", "Z"),
        contracts=contracts,
    )


def test_valid_indicative_quote_normalizes_but_is_not_execution_eligible():
    now = datetime(2026, 12, 30, 19, 0, tzinfo=timezone.utc)
    result = normalize_alpaca_snapshot(make_snapshot(now), now=now)

    assert len(result.quotes) == 1
    quote = result.quotes[0]
    assert result.quality_passed is True
    assert quote.quote_quality_passed is True
    assert quote.provider == "alpaca"
    assert quote.feed == "indicative"
    assert quote.midpoint == Decimal("1.25")
    assert quote.spread_fraction == Decimal("0.08")
    assert quote.open_interest == 725
    assert quote.open_interest_date == date(2026, 12, 29)
    assert result.open_interest_complete is True
    assert result.is_consolidated_nbbo is False
    assert quote.execution_eligible is False
    assert result.execution_eligible is False


def test_stale_quote_fails_quality_check():
    now = datetime(2026, 12, 30, 19, 0, tzinfo=timezone.utc)
    stale = (now - timedelta(seconds=45)).isoformat().replace("+00:00", "Z")
    result = normalize_alpaca_snapshot(
        make_snapshot(now, quote_timestamp=stale), now=now
    )

    assert result.quality_passed is False
    assert "quote_is_stale" in result.quotes[0].quality_issues


@pytest.mark.parametrize(
    ("bid", "ask", "expected_issue"),
    [
        (None, Decimal("1.30"), "missing_bid_or_ask"),
        (Decimal("0"), Decimal("1.30"), "non_positive_bid_or_ask"),
        (Decimal("1.40"), Decimal("1.30"), "crossed_market"),
        (Decimal("1.00"), Decimal("1.40"), "bid_ask_spread_exceeds_quality_limit"),
    ],
)
def test_bad_prices_are_retained_with_blocking_quality_reasons(
    bid, ask, expected_issue
):
    now = datetime(2026, 12, 30, 19, 0, tzinfo=timezone.utc)
    result = normalize_alpaca_snapshot(
        make_snapshot(now, bid=bid, ask=ask), now=now
    )

    assert result.quality_passed is False
    assert expected_issue in result.quotes[0].quality_issues


def test_missing_timestamp_is_not_silently_accepted():
    now = datetime(2026, 12, 30, 19, 0, tzinfo=timezone.utc)
    snapshot = make_snapshot(now)
    quote = snapshot.quotes[0]
    bad_quote = AlpacaIndicativeOptionQuote(
        contract_symbol=quote.contract_symbol,
        bid=quote.bid,
        ask=quote.ask,
        bid_size=quote.bid_size,
        ask_size=quote.ask_size,
        quote_timestamp=None,
    )
    snapshot = AlpacaOptionChainSnapshot(
        underlying=snapshot.underlying,
        feed=snapshot.feed,
        observed_at=snapshot.observed_at,
        quotes=(bad_quote,),
        request_id=snapshot.request_id,
        contracts=snapshot.contracts,
    )
    result = normalize_alpaca_snapshot(snapshot, now=now)

    assert "missing_quote_timestamp" in result.quotes[0].quality_issues
    assert result.quality_passed is False


def test_contract_without_snapshot_is_reported_at_batch_level():
    now = datetime(2026, 12, 30, 19, 0, tzinfo=timezone.utc)
    snapshot = make_snapshot(now, symbols=(
        "SPY270129C00729000",
        "SPY270129C00730000",
    ))
    snapshot = AlpacaOptionChainSnapshot(
        underlying=snapshot.underlying,
        feed=snapshot.feed,
        observed_at=snapshot.observed_at,
        quotes=snapshot.quotes[:1],
        request_id=snapshot.request_id,
        contracts=snapshot.contracts,
    )
    result = normalize_alpaca_snapshot(snapshot, now=now)

    assert result.missing_snapshot_symbols == ("SPY270129C00730000",)
    assert result.quality_passed is False


def test_unmatched_snapshot_symbol_is_reported():
    now = datetime(2026, 12, 30, 19, 0, tzinfo=timezone.utc)
    snapshot = make_snapshot(now)
    unmatched = AlpacaIndicativeOptionQuote(
        contract_symbol="SPY270129P00729000",
        bid=Decimal("1.20"),
        ask=Decimal("1.30"),
        bid_size=5,
        ask_size=7,
        quote_timestamp=(now - timedelta(seconds=2)).isoformat().replace("+00:00", "Z"),
    )
    snapshot = AlpacaOptionChainSnapshot(
        underlying=snapshot.underlying,
        feed=snapshot.feed,
        observed_at=snapshot.observed_at,
        quotes=snapshot.quotes + (unmatched,),
        request_id=snapshot.request_id,
        contracts=snapshot.contracts,
    )
    result = normalize_alpaca_snapshot(snapshot, now=now)

    assert result.unmatched_snapshot_symbols == ("SPY270129P00729000",)
    assert result.quality_passed is False


def test_future_timestamp_beyond_skew_is_blocked():
    now = datetime(2026, 12, 30, 19, 0, tzinfo=timezone.utc)
    future = (now + timedelta(seconds=10)).isoformat().replace("+00:00", "Z")
    result = normalize_alpaca_snapshot(
        make_snapshot(now, quote_timestamp=future), now=now
    )

    assert "quote_timestamp_too_far_in_future" in result.quotes[0].quality_issues


def test_naive_current_time_is_rejected():
    snapshot_now = datetime(2026, 12, 30, 19, 0, tzinfo=timezone.utc)
    with pytest.raises(ValueError, match="now must be timezone-aware"):
        normalize_alpaca_snapshot(
            make_snapshot(snapshot_now),
            now=datetime(2026, 12, 30, 19, 0),
        )


def test_missing_snapshot_batch_is_not_execution_eligible():
    now = datetime(2026, 12, 30, 19, 0, tzinfo=timezone.utc)
    result = normalize_alpaca_snapshot(make_snapshot(now), now=now)

    assert result.execution_eligible is False



def test_contracts_without_open_interest_are_not_complete_liquidity_metadata():
    from dataclasses import replace

    now = datetime(2026, 12, 30, 19, 0, tzinfo=timezone.utc)
    snapshot = make_snapshot(now)
    missing_metadata_contract = replace(
        snapshot.contracts[0], open_interest=None, open_interest_date=None
    )
    snapshot = AlpacaOptionChainSnapshot(
        underlying=snapshot.underlying,
        feed=snapshot.feed,
        observed_at=snapshot.observed_at,
        quotes=snapshot.quotes,
        request_id=snapshot.request_id,
        contracts=(missing_metadata_contract,),
    )
    result = normalize_alpaca_snapshot(snapshot, now=now)

    assert result.quality_passed is True
    assert result.open_interest_complete is False
    assert result.open_interest_coverage_count == 0


def test_zero_displayed_size_fails_quote_quality_check():
    now = datetime(2026, 12, 30, 19, 0, tzinfo=timezone.utc)
    snapshot = make_snapshot(now)
    quote = snapshot.quotes[0]
    zero_size_quote = AlpacaIndicativeOptionQuote(
        contract_symbol=quote.contract_symbol,
        bid=quote.bid,
        ask=quote.ask,
        bid_size=0,
        ask_size=quote.ask_size,
        quote_timestamp=quote.quote_timestamp,
    )
    snapshot = AlpacaOptionChainSnapshot(
        underlying=snapshot.underlying,
        feed=snapshot.feed,
        observed_at=snapshot.observed_at,
        quotes=(zero_size_quote,),
        request_id=snapshot.request_id,
        contracts=snapshot.contracts,
    )
    result = normalize_alpaca_snapshot(snapshot, now=now)

    assert "bid_size_below_quality_minimum" in result.quotes[0].quality_issues
    assert result.quality_passed is False
