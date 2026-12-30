"""Run a minimal read-only Alpaca indicative options-feed smoke test.

Run from agent_orchestrator:
    python scripts/alpaca_options_smoke_test.py

Credentials are loaded from the local .env file and are never printed.
This script only calls the Alpaca Market Data API; it cannot submit orders.
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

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
        result = await client.get_option_chain_snapshot("SPY", limit=5)
    except AlpacaMarketDataConfigurationError as exc:
        print(f"CONFIGURATION ERROR: {exc}")
        return 2
    except AlpacaMarketDataError as exc:
        print(f"DATA ACCESS ERROR: {exc}")
        return 3

    print("ALPACA MARKET-DATA CONNECTION: SUCCESS")
    print(f"Underlying: {result.underlying}")
    print(f"Feed: {result.feed}")
    print(f"Snapshots returned: {len(result.quotes)}")
    print(f"Observed at (UTC): {result.observed_at.isoformat()}")
    print(f"Consolidated NBBO: {result.is_consolidated_nbbo}")
    print(f"Execution eligible: {result.execution_eligible}")
    if result.request_id:
        print(f"Request ID: {result.request_id}")

    for quote in result.quotes[:5]:
        print(
            f"{quote.contract_symbol} | bid={quote.bid} x {quote.bid_size} "
            f"| ask={quote.ask} x {quote.ask_size} "
            f"| quote_time={quote.quote_timestamp}"
        )

    if not result.quotes:
        print("No option snapshots were returned for SPY.")
        return 4
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
