# Robinhood Options Orchestrator — Foundation v0.1

This is a separate, non-deployed foundation for the options-only autonomous trading system. It lives under agent_orchestrator/ so the existing Massive MCP server, its root dependencies, and Render's current master deployment remain untouched.

## What exists in v0.1

- Strict data contracts for option contracts, proposals, account snapshots, and explicit risk policies.
- A deterministic, fail-closed risk gate for long call/put opening proposals.
- Quote and account-snapshot freshness checks, quote-quality and consolidated-NBBO provenance checks, dated open-interest freshness, spread/DTE filters, buying-power check, trade sizing, aggregate open risk, daily loss and trade-count limits.
- Authenticated, read-only adapter for the existing Massive MCP service. It calls only search_endpoints, call_api, and query_data; it uses MASSIVE_MCP_AUTH_TOKEN and does not need the Massive API key itself.
- Documented market-data source matrix covering Alpaca Basic indicative options/IEX equities for development, Databento OPRA/EQUS for future licensed data, Massive EOD/reference data, and Robinhood broker/account state.
- Alpaca Basic read-only integration specification with explicit feed-quality labels and live-execution rejection.
- Normalized options quote records with provider provenance, timestamp/price/spread/displayed-size checks, missing-snapshot reporting, and Alpaca contract open-interest metadata plus its reference date.
- Separate research-stage liquidity screen that checks quote quality, minimum open interest, and open-interest reference-date age; the screen is not an execution authorization.
- Typed research evidence records distinguish historical facts, current market observations, agent interpretations, and hypothetical projections while retaining provenance, uncertainty, contradiction links, freshness TTLs, agent versions, and proposal/decision/trade links.
- SQLite journal with idempotency-key protection. The journal records BLOCKED or READY_FOR_PAPER_REVIEW decisions and append-only research evidence with deterministic retrieval and duplicate detection.
- Settings default to execution disabled. EXECUTION_MODE=live is rejected.
- Unit tests for the risk gate, idempotency, persistence, disabled execution defaults, and read-only Alpaca data adapter.

## Data-source architecture

See [DATA_SOURCE_MATRIX.md](DATA_SOURCE_MATRIX.md) for the current source of truth for every required input and [ALPACA_INTEGRATION_SPEC.md](ALPACA_INTEGRATION_SPEC.md) for the free Alpaca Basic implementation plan. Alpaca Basic is the first development feed: its options indicative quotes are modified/non-consolidated, and its stock coverage is IEX only. Those feeds cannot authorize live order execution. Databento OPRA.PILLAR and EQUS.SIP remain future candidates pending entitlement and licensing verification. The existing NQ futures dataset GLBX.MDP3 is separate and does not prove equity-options entitlement.

## Data access blocker

Render's current logs show HTTP 403 responses for an Options snapshot and two SPY endpoints under Stocks. Massive's entitlements are product-specific; see [DATA_ENTITLEMENTS.md](DATA_ENTITLEMENTS.md) for the endpoint mapping and safe verification checklist. No subscription or Render secret was changed.

## Deliberate non-capabilities

This version does not connect to Robinhood, submit/cancel/replace orders, generate strategy signals, ingest broker positions, make LLM decisions, or write to Obsidian. There is no live broker adapter. Research evidence is an input to future analysis, not a decision authority. READY_FOR_PAPER_REVIEW is not a broker authorization and must never be interpreted as permission to place an order.

## Local setup

The orchestrator supports Python `>=3.12,<3.15`. On Windows, Python 3.15.3 currently hangs while creating the asyncio event loop in this environment, before HTTPX or its `MockTransport` can run. Use an installed Python 3.12–3.14 interpreter for the full test suite; do not replace the existing environment blindly.

Run the commands from the `agent_orchestrator` directory in PowerShell:

    py -3 -m venv .venv
    .\.venv\Scripts\Activate.ps1
    python -m pip install -e ".[dev]"
    Copy-Item .env.example .env

Open the new `.env` file in VS Code and fill in `ALPACA_API_KEY` and `ALPACA_SECRET_KEY` using the PAPER account key pair. Never commit or share that file; `.env` is ignored by Git.

Run the read-only smoke test:

    python scripts/alpaca_options_smoke_test.py

The test reads an IEX SPY reference quote, discovers active SPY contracts and their available open-interest metadata through read-only paper-API GET requests, fetches at most six exact-symbol indicative option snapshots, and runs quote-quality normalization plus a separate research liquidity screen. The displayed liquidity screen uses an explicit provisional minimum open interest of 500 and maximum open-interest age of five calendar days; both values are configurable and require strategy-specific validation. Open interest is dated contract metadata, not an intraday quote. The test never calls an order endpoint or submits an order. The indicative feed is not consolidated OPRA NBBO and cannot authorize live trading.

Run automated tests:

    pytest -q

## Runtime safety defaults

    EXECUTION_MODE=disabled
    TRADING_ENABLED=false
    DATABASE_PATH=./data/options_agent.sqlite3
    MASSIVE_MCP_URL=https://mcp-massive-g0b4.onrender.com/mcp
    MASSIVE_MCP_AUTH_TOKEN=<set as a secret; never commit>

Risk limits are supplied explicitly to RiskPolicy; no strategy or policy defaults are silently activated. The initial supported order intent is BUY_TO_OPEN for one listed call or put contract. Contract multiplier is explicit (default 100), and the declared maximum loss must cover premium at the submitted limit.

## Next integration milestones

1. Set the orchestrator service's MASSIVE_MCP_AUTH_TOKEN to the existing Render service's MCP_AUTH_TOKEN using Render secret configuration; never copy the value into GitHub or Obsidian.
2. Run the read-only Alpaca Basic indicative-options smoke test locally using the paper-account API keys; follow [ALPACA_INTEGRATION_SPEC.md](ALPACA_INTEGRATION_SPEC.md).
3. Add and verify the read-only Alpaca Basic adapter and normalized quote-quality labels; reject indicative/IEX-only data for live execution.
4. Validate the research liquidity thresholds and OI-date freshness policy against the strategies and instruments the system will use.
5. Add specialized market/strategy analysis as a separate evidence- and proposal-producing layer; no model may bypass evaluate_proposal.
6. Add durable Postgres persistence and explicit broker account/position reconciliation.
7. Implement a single Robinhood adapter only after current account permissions and order semantics are verified. Keep approval/paper gates in place.
8. Add event-driven Obsidian ingestion for the typed evidence/audit records and operational monitoring.
9. Test in shadow/paper mode before separately reviewing any live-execution capability.

## Architecture rule

Research providers and model agents may propose and explain. Only the orchestrator can pass a proposal to the risk gate. A future execution gateway must be the only component with broker order-write credentials. The Massive MCP remains a data provider, not an execution authority.
