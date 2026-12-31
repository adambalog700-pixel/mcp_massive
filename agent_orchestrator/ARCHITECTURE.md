# Architecture

## Target

```text
Read-only market/MCP providers
        ↓
Specialized research agents → Obsidian research memory
        ↓ evidence-backed StrategyProposal
Options strategy analysis → deterministic risk gate
        ├─ BLOCKED → audit journal
        └─ READY_FOR_PAPER_REVIEW → paper/human review
                                      ↓ future isolated gateway
                               Robinhood execution
                                      ↓
                 position monitoring, reconciliation, evaluation
```

## Current foundation

- Immutable domain contracts define option contracts, proposals, portfolio snapshots, policies, and decisions.
- The risk engine is deterministic, fail-closed, and has no broker calls. It checks identity, freshness, DTE, quote quality/provenance, open interest, spread, max loss, buying power, trade count, per-trade risk, aggregate risk, and daily loss.
- `research.py` defines immutable evidence records with explicit fact/observation/interpretation/projection types, provenance, uncertainty, freshness TTL, contradiction/support links, agent version, and downstream relationship links.
- `research_agents.py` defines the bounded `ResearchRequest`/`ResearchAgent` interface and validates agent output scope and identity. It deliberately exposes no trade proposal, risk, or execution authority.
- `liquidity_agent.py` implements the first concrete research agent: it transforms normalized option quotes and the research liquidity screen into non-executable evidence without network or broker side effects.
- Alpaca is GET-only development data: IEX underlying references and indicative options are explicitly non-consolidated and execution-ineligible.
- Massive MCP is limited to `search_endpoints`, `call_api`, and `query_data`.
- SQLite stores idempotent `BLOCKED` and `READY_FOR_PAPER_REVIEW` decisions plus append-only evidence records with content-hash duplicate detection and deterministic filters.
- Execution is disabled by default; Robinhood execution is not implemented.

## Future boundaries

Research agents, Obsidian memory, strategy analyzers, monitoring, and evaluation must not bypass the risk gate. A future Robinhood gateway must isolate write credentials, require explicit approval policy, support idempotency and a kill switch, and remain separate from research/MCP agents. Secrets never enter source, Obsidian, or audit text.
