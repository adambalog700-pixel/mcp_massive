"""Run a bounded, read-only Alpaca indicative options data test.

From agent_orchestrator:
    python scripts/alpaca_options_smoke_test.py

This reads IEX underlying reference data, contract metadata, and indicative
option snapshots. It runs quote-quality normalization plus a separate
research-stage liquidity screen. It never calls an order endpoint.
"""

from __future__ import annotations

import asyncio
import sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
load_dotenv(ROOT / ".env")

from agent_orchestrator.alpaca import (  # noqa: E402
    AlpacaIndicativeOptionsClient,
    AlpacaMarketDataConfigurationError,
    AlpacaMarketDataError,
)
from agent_orchestrator.liquidity import (  # noqa: E402
    LiquidityPolicy,
    evaluate_liquidity,
)
from agent_orchestrator.market_data import (  # noqa: E402
    MarketDataQualityPolicy,
    normalize_alpaca_snapshot,
)


async def main() -> int:
    try:
        client = AlpacaIndicativeOptionsClient()
        result = await client.get_near_the_money_option_snapshots(
            "SPY",
            min_dte=14,
            max_dte=45,
            per_side=3,
        )
    except AlpacaMarketDataConfigurationError as exc:
        print(f"CONFIGURATION ERROR: {exc}")
        return 2
    except AlpacaMarketDataError as exc:
        print(f"DATA ACCESS ERROR: {exc}")
        return 3

    today = datetime.now(ZoneInfo("America/New_York")).date()
    normalized = normalize_alpaca_snapshot(
        result,
        policy=MarketDataQualityPolicy(),
        now=datetime.now(timezone.utc),
    )
    # Provisional research filter: existing risk-policy OI floor, plus an
    # explicit four-calendar-day age allowance for the typical OI publication lag.
    liquidity_policy = LiquidityPolicy(
        min_open_interest=500,
        max_open_interest_age_days=4,
    )
    liquidity = evaluate_liquidity(normalized, liquidity_policy, as_of=today)
    liquidity_by_symbol = {item.symbol: item for item in liquidity.decisions}

    print("ALPACA MARKET-DATA CONNECTION: SUCCESS")
    print(f"Underlying: {result.underlying}")
    print("Underlying reference feed: IEX")
    print(f"Underlying IEX midpoint: {result.underlying_midpoint}")
    print(f"Underlying quote time: {result.underlying_quote_timestamp}")
    print(f"Options feed: {result.feed}")
    print(f"Selected contracts: {len(result.contracts)}")
    print(f"Option snapshots returned: {len(result.quotes)}")
    print(f"Normalized quotes: {len(normalized.quotes)}")
    print(
        "Quotes passing quality checks: "
        f"{normalized.quote_quality_passed_count}/{len(normalized.quotes)}"
    )
    print(f"Batch quality passed: {normalized.quality_passed}")
    print(
        "Open-interest metadata coverage: "
        f"{normalized.open_interest_coverage_count}/{len(normalized.quotes)}"
    )
    print(f"Open-interest metadata complete: {normalized.open_interest_complete}")
    print(f"Missing snapshots: {normalized.missing_snapshot_symbols}")
    print(f"Unmatched snapshots: {normalized.unmatched_snapshot_symbols}")
    print(
        "Research liquidity screen: "
        f"{liquidity.eligible_count}/{len(liquidity.decisions)} pass"
    )
    print(
        "Liquidity policy: "
        f"minimum OI={liquidity_policy.min_open_interest}, "
        f"maximum OI age={liquidity_policy.max_open_interest_age_days} calendar days"
    )
    print(f"Liquidity batch complete: {liquidity.batch_complete}")
    print(f"Liquidity screen passed: {liquidity.passed}")
    print(f"Observed at (UTC): {result.observed_at.isoformat()}")
    print(f"Consolidated OPRA NBBO: {result.is_consolidated_nbbo}")
    print(f"Execution eligible: {normalized.execution_eligible}")
    if result.request_id:
        print(f"Request ID: {result.request_id}")

    print("\nSelected near-the-money contracts (14–45 calendar DTE):")
    for quote in normalized.quotes:
        dte = (quote.expiration_date - today).days
        spread = (
            f"{quote.spread_fraction:.2%}"
            if quote.spread_fraction is not None
            else "unavailable"
        )
        quality = "PASS" if quote.quote_quality_passed else "BLOCKED"
        issues = ",".join(quote.quality_issues) if quote.quality_issues else "none"
        decision = liquidity_by_symbol.get(quote.symbol)
        liquidity_label = (
            "BLOCKED" if decision is None or not decision.eligible else "PASS"
        )
        liquidity_reasons = (
            ",".join(decision.reasons)
            if decision is not None and decision.reasons
            else "none"
        )
        oi_age = (
            str(decision.open_interest_age_days)
            if decision is not None and decision.open_interest_age_days is not None
            else "unknown"
        )
        print(
            f"{quote.symbol} | {quote.option_type.upper()} "
            f"| strike={quote.strike} "
            f"| expiration={quote.expiration_date} | DTE={dte} "
            f"| bid={quote.bid} x {quote.bid_size} "
            f"| ask={quote.ask} x {quote.ask_size} "
            f"| spread={spread} | OI={quote.open_interest} "
            f"| OI_date={quote.open_interest_date} | OI_age={oi_age}d "
            f"| quote_quality={quality} | liquidity={liquidity_label} "
            f"| liquidity_reasons={liquidity_reasons} "
            f"| quote_issues={issues} | quote_time={quote.quote_timestamp}"
        )

    if not normalized.quotes:
        print("No option snapshots were returned for the selected contracts.")
        return 4
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
