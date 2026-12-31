# Roadmap

## Foundation hardening — current

- [x] Strict contracts, deterministic risk gate, market-data quality/provenance, dated open-interest checks.
- [x] Read-only Alpaca and allowlisted Massive MCP adapters.
- [x] Idempotent SQLite decision journal and disabled execution defaults.
- [x] Typed research evidence records and append-only SQLite evidence retrieval.
- [x] Define a research-only agent interface that emits validated evidence batches.
- [x] Implement the first read-only liquidity evidence agent over normalized market data.
- [x] Persistent project state and collaboration handoff documents.
- [ ] Diagnose the Alpaca test-runner hang and complete all 57 orchestrator tests.

## Research and memory

- [ ] Add additional specialized agents for volatility, catalysts, and portfolio context.
- [ ] Add read-only MCP integrations with allowlists, timeouts, provenance, and redaction.
- [ ] Design Obsidian note schemas and event-driven ingestion without secrets.

## Strategy and shadow operation

- [ ] Add options strategy analyzers that produce `StrategyProposal` objects.
- [ ] Add simulated fills, paper/shadow scheduling, portfolio accounting, and operational monitoring.
- [ ] Add deterministic replay fixtures and failure recovery.

## Broker boundary and evaluation

- [ ] Add durable persistence and read-only Robinhood account/position reconciliation.
- [ ] Specify a separately reviewed Robinhood execution gateway, approval policy, idempotency, and kill switch.
- [ ] Record fills, slippage, P&L, risk utilization, attribution, and post-trade reviews.

No live trading, production deployment, paid infrastructure, or account-permission change is in scope without explicit user approval and a separate safety review.
