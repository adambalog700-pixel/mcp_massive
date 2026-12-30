# Agent Guide

This is a personal Autonomous AI Options Trading System, independent of NQ Trader. Work only on `agent-orchestrator-foundation-v0.1`. Never modify `master`, deploy to Render, change broker settings, incur paid infrastructure costs, or submit/cancel/replace real orders.

- Never read, print, commit, or expose `.env` credentials.
- Preserve user changes and inspect status before editing.
- Use read-only market data and local/paper testing.
- Keep execution disabled by default; `READY_FOR_PAPER_REVIEW` is not broker authorization.
- Research agents and MCP integrations may propose and explain only; the orchestrator risk gate is the sole approval authority.
- Research evidence is immutable, provenance-preserving input to future analysis; it cannot authorize execution. Preserve evidence type, uncertainty, contradiction links, and freshness metadata.
- Review `git diff`, `git diff --check`, and `git status` before handoff.
- Run the orchestrator suite from `agent_orchestrator/` using its existing `.venv`.
- Update `PROJECT_STATE.md` and `HANDOFF.md` after every major task.
