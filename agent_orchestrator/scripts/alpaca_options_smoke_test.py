"""Run a bounded, read-only Alpaca indicative options data test.

From agent_orchestrator:
    python scripts/alpaca_options_smoke_test.py

Uses the IEX stock quote only to select a near-the-money contract window,
then requests exact option symbols on Alpaca's free indicative feed.
No Trading API order endpoints are called.
"""

from __future__ import annotations

import asyncio
import sys
from datetime import datetime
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

    contracts_by_symbol = {
        contract.symbol: contract for contract in result.contracts
    }
    today = datetime.now(ZoneInfo("America/New_York")).date()

    print("ALPACA MARKET-DATA CONNECTION: SUCCESS")
    print(f"Underlying: {result.underlying}")
    print(f"Underlying reference feed: IEX")
    print(f"Underlying IEX midpoint: {result.underlying_midpoint}")
    print(f"Underlying quote time: {result.underlying_quote_timestamp}")
    print(f"Options feed: {result.feed}")
    print(f"Selected contracts: {len(result.contracts)}")
    print(f"Option snapshots returned: {len(result.quotes)}")
    print(f"Observed at (UTC): {result.observed_at.isoformat()}")
    print(f"Consolidated OPRA NBBO: {result.is_consolidated_nbbo}")
    print(f"Execution eligible: {result.execution_eligible}")
    if result.request_id:
        print(f"Request ID: {result.request_id}")

    print("\nSelected near-the-money contracts (14–45 calendar DTE):")
    for quote in result.quotes:
        contract = contracts_by_symbol.get(quote.contract_symbol)
        if contract is None:
            continue
        dte = (contract.expiration_date - today).days
        print(
            f"{quote.contract_symbol} | {contract.option_type.upper()} "
            f"| strike={contract.strike_price} "
            f"| expiration={contract.expiration_date} | DTE={dte} "
            f"| bid={quote.bid} x {quote.bid_size} "
            f"| ask={quote.ask} x {quote.ask_size} "
            f"| quote_time={quote.quote_timestamp}"
        )

    if not result.quotes:
        print("No option snapshots were returned for the selected contracts.")
        return 4
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
