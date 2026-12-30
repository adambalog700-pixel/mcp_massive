# Robinhood Options Orchestrator — Foundation v0.1

This is a separate, non-deployed foundation for the options-only autonomous trading system. It lives under agent_orchestrator/ so the existing Massive MCP server, its root dependencies, and Render's current master deployment remain untouched.

## What exists in v0.1

- Strict data contracts for option contracts, proposals, account snapshots, and explicit risk policies.
- A deterministic, fail-closed risk gate for long call/put opening proposals.
- Quote and account-snapshot freshness checks, spread/open-interest/DTE filters, buying-power check, trade sizing, aggregate open risk, daily loss and trade-count limits.
- SQLite journal with idempotency-key protection. The journal records BLOCKED or READY_FOR_PAPER_REVIEW decisions.
- Settings default to execution disabled. EXECUTION_MODE=live is rejected.
- Unit tests for the risk gate, idempotency, persistence, and disabled execution defaults.

## Deliberate non-capabilities

This version does not connect to Robinhood, submit/cancel/replace orders, generate strategy signals, ingest broker positions, make LLM decisions, or write to Obsidian. There is no live broker adapter. READY_FOR_PAPER_REVIEW is not a broker authorization and must never be interpreted as permission to place an order.

## Local setup

    cd agent_orchestrator
    python -m venv .venv
    python -m pip install -e ".[dev]"
    pytest -q

## Runtime safety defaults

    EXECUTION_MODE=disabled
    TRADING_ENABLED=false
    DATABASE_PATH=./data/options_agent.sqlite3

Risk limits are supplied explicitly to RiskPolicy; no strategy or policy defaults are silently activated. The initial supported order intent is BUY_TO_OPEN for one listed call or put contract. Contract multiplier is explicit (default 100), and the declared maximum loss must cover premium at the submitted limit.

## Next integration milestones

1. Resolve and validate Massive entitlements for options snapshots, quotes, and required underlying data.
2. Add a read-only Massive adapter with response normalization and data provenance.
3. Add market/strategy analysis as a separate proposal-producing layer; no model may bypass evaluate_proposal.
4. Add durable Postgres persistence and explicit broker account/position reconciliation.
5. Implement a single Robinhood adapter only after current account permissions and order semantics are verified. Keep approval/paper gates in place.
6. Add event-driven Obsidian ingestion and operational monitoring.
7. Test in shadow/paper mode before separately reviewing any live-execution capability.

## Architecture rule

Research providers and model agents may propose and explain. Only the orchestrator can pass a proposal to the risk gate. A future execution gateway must be the only component with broker order-write credentials. The Massive MCP remains a data provider, not an execution authority.
