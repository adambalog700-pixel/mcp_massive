# Project State

Last verified: 2026-12-30 (America/Chicago)

## Git checkpoint

- Root: `C:/Users/adaml/Projects/Robinhood-Autonomous-Options`
- Branch: `agent-orchestrator-foundation-v0.1`
- Remote: `origin` → `https://github.com/adambalog700-pixel/mcp_massive.git`
- Verified base HEAD before this development task: `3dcd875e9bd184bb9382ff6c2bb15d941733551e`
- Parent/base HEAD before documentation: `f481a3300b77eda98a1e998d27295ddea14cc432`
- Local branch matched `origin/agent-orchestrator-foundation-v0.1`; no fast-forward was needed.
- Worktree was clean before documentation edits. No `.env` contents or credentials were read or exposed.
- No `master` branch was modified; no Render deployment, broker-account change, live order, or paid infrastructure action occurred.

## Objective

Build a personal Autonomous AI Options Trading System, independent of NQ Trader, with specialized market-research agents, MCP integrations, persistent Obsidian memory, options strategy analysis, centralized deterministic risk controls, Robinhood execution, position monitoring, audit history, and continuous performance evaluation. The system remains read-only/paper-only until a separately reviewed live capability is explicitly authorized.

## Verified implementation

- Immutable contracts cover option contracts, strategy proposals, portfolio snapshots, explicit risk policies, and risk decisions.
- The risk gate is deterministic and fail-closed: account identity, quote/portfolio freshness, DTE, quote quality, consolidated NBBO provenance, open-interest value/minimum/date/freshness, spread, max-loss/premium consistency, buying power, daily opening limits, per-trade risk, aggregate open risk, and daily loss limits are enforced.
- Alpaca is GET-only and read-only for IEX underlying references, bounded contract discovery, dated open-interest metadata, and indicative option snapshots. Indicative/IEX-only data is non-consolidated and execution-ineligible.
- Massive MCP is restricted to `search_endpoints`, `call_api`, and `query_data`.
- Liquidity screening is separate research-stage logic, not execution authorization.
- SQLite journaling stores `BLOCKED` and `READY_FOR_PAPER_REVIEW` decisions with idempotency protection.
- Typed research evidence records now distinguish historical facts, market observations, agent interpretations, and hypothetical projections. They retain provenance, uncertainty, support/contradiction links, freshness TTLs, agent identity/version, and proposal/decision/trade links.
- SQLite now has append-only evidence persistence with content-hash duplicate detection, same-ID idempotent retries, conflicts, and deterministic underlying/category/tag/source/time/freshness retrieval.
- Evidence retrieval applies tag/freshness filters before the requested limit, preventing nonmatching newest records from suppressing valid results.
- `research_agents.py` now defines a bounded `ResearchRequest`/`ResearchAgent` interface and validates agent output scope and identity without exposing any execution authority.
- `liquidity_agent.py` implements a first concrete read-only agent that converts normalized quotes and the separate liquidity screen into non-executable evidence.
- Settings default to `EXECUTION_MODE=disabled`; live mode is rejected.
- Robinhood execution, broker positions, strategy signals, LLM authority, Obsidian writes, and live trading are not implemented.

## Verification and current blockers

- Targeted deterministic-core suite: **29 passed** using `agent_orchestrator/.venv`.
- Research evidence/agent tests: **10 passed** using `agent_orchestrator/.venv`.
- Full orchestrator collection after the liquidity agent addition: **67 tests collected**, but it stalls at `tests/test_alpaca.py::test_snapshot_requests_indicative_feed_and_parses_quotes` under existing Python 3.15.3 / pytest 9.2.0. A direct `asyncio.run(asyncio.sleep(0))` control test hangs identically, with traceback in Python's `socket.py::_fallback_socketpair` during Windows event-loop creation. Plugin autoload disabled and explicit selector policy produce the same result. This is an environment/runtime compatibility failure, not HTTPX or MockTransport.
- Root-level pytest was an environment-layout mismatch because the orchestrator venv lacks the unrelated root MCP project's dependencies; no packages were installed.
- Supported Python metadata is `>=3.12,<3.15`; Python 3.15 is excluded pending a runtime fix because asyncio cannot create an event loop in this Windows environment. `py -0p` is unavailable and no 3.12–3.14 interpreter was found.
- Latest risk-gate history is present on the verified base: `f481a33 Document provenance and OI freshness risk enforcement`.

## Exact next task

Run the full 67-test orchestrator suite under a supported Python 3.12–3.14 environment, then add the next read-only specialized agent for volatility or catalysts. Do not install packages blindly or weaken read-only/fail-closed safety.
