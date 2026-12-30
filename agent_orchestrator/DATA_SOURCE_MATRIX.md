# Market Data Source Matrix — Options Orchestrator

Last reviewed: 2026-12-30

This document defines the source of truth for each input. It is a design and verification matrix, not evidence that the account currently has each dataset licensed. The orchestrator must check source entitlement, timestamp, completeness, and data quality before any value can enter a decision.

## Source-of-truth matrix

| Required input | Preferred source | Dataset / interface | Notes and constraints |
|---|---|---|---|
| Equity-option contract universe | Alpaca Basic for initial development; Databento later if licensed | Alpaca options contracts / chain endpoints; Databento `OPRA.PILLAR`, `definition` | Use Alpaca's API to discover contract symbols, then verify contract identity and expirations. Databento remains the preferred historical reference source only when data cost and licensing are approved. |
| Equity-option best bid / offer | Alpaca Basic for pipeline development; verified OPRA source required before live execution | Alpaca `indicative` options feed; Databento `OPRA.PILLAR` `CMBP-1` or `CBBO-1s` | Alpaca Basic provides modified indicative quotes, not actual OPRA NBBO. It is for development/monitoring only and must not authorize live orders. For live execution decisions, verify consolidated quotes and licensing. |
| Option trade prints / volume | Alpaca Basic for development; Databento if approved | Alpaca indicative trades; Databento `OPRA.PILLAR`, `trades` or `TCBBO` | Alpaca indicative trades are derivative and delayed by 15 minutes. OPRA does not disseminate buyer/seller aggressor side; do not infer aggressor direction where source does not provide it. |
| Option open interest | Databento | `OPRA.PILLAR`, `statistics` | Treat as published statistics with an explicit as-of date/time, not as a continuously updating intraday field. Do not use stale or missing OI as if it were current. |
| Underlying stock / ETF quote | Alpaca Basic for initial development | Alpaca IEX feed; Databento `EQUS.SIP` for consolidated SIP | Alpaca Basic equity feed covers IEX, not consolidated NBBO. It is suitable for development and rough context only, not a market-wide reference for an execution gate. `EQUS.SIP` access is unverified. |
| Underlying stock / ETF BBO fallback | Databento | `EQUS.MINI`, `mbp-1` / BBO | Candidate lower-complexity aggregated BBO source if `EQUS.SIP` is not licensed. It is not the same thing as the official SIP NBBO; label the source and semantics. Verify current product access. |
| Historical options research / backtests | Alpaca Basic for recent-window development; Databento only within confirmed credits/budget | Alpaca historical options API; Databento `OPRA.PILLAR` historical service | Alpaca Basic historical endpoints are limited to the most recent 15 minutes. Alpaca indicative quotes are not OPRA. Databento requests must be narrowly scoped and cost-estimated before running. |
| Historical underlying research | Alpaca Basic for recent-window development; Databento if approved | Alpaca IEX historical API; Databento `EQUS.SIP` historical service | Alpaca Basic stock coverage is IEX, and historical data is limited to the latest 15 minutes. Do not treat it as a full market-wide consolidated history. |
| End-of-day / technical / reference data | Massive | Existing read-only Massive MCP; endpoints allowed by the active Stocks / Options tiers | Current account reports Stocks Basic and Options Basic. Keep Massive for permitted EOD/reference/research uses; do not depend on its current Basic plan for snapshots or live quotes. The recent 403 log excerpts did not include response bodies, so exact causes remain unproven. |
| Portfolio, options buying power, positions, open orders, fills, account permissions | Robinhood | Authenticated broker/account interface | Broker is authoritative for account state, permissions, balances, order status, and fills. Never infer these from market-data vendors. The broker integration is not yet present in orchestrator v0.1. |
| Implied volatility and Greeks | Orchestrator calculation | Derived from fresh option quote + fresh underlying quote + time/contract terms + explicit rate/dividend assumptions | Databento supplies raw market data rather than vendor-model IV/Greeks. Store model inputs and method/version. A midpoint-derived IV is an estimate, not a broker executable price. |
| Execution / fill prices | Robinhood | Broker order/fill records | Databento trade prints are market context, not proof that the agent filled at that price. |
| NQ futures context (separate NQ Trader) | Databento | `GLBX.MDP3` | The user's existing futures work uses this dataset. It is not an equity-options subscription and does not grant `OPRA.PILLAR` or `EQUS.SIP` access. Keep the NQ pipeline separate from this options orchestrator. |

## Entitlement status — not yet confirmed

Known from the current project conversation:

- Massive Stocks: Basic.
- Massive Options: Basic.
- Massive Currencies, Futures, and Indices: Basic.
- The user's existing Databento Python package and NQ futures workflow are known from the separate NQ-Trader environment.
- The orchestrator branch currently has a read-only Massive MCP adapter only. It does not yet have a Databento adapter, Robinhood adapter, or live feed.

Not yet verified:

- Whether this Databento account has live and historical access to `OPRA.PILLAR`.
- Whether the account has live and historical access to the newly released `EQUS.SIP`.
- Whether the current API key has the necessary dataset permissions.
- Whether daily OPRA statistics meet the strategy's open-interest freshness requirements.
- Whether any usage-based historical download is covered by existing credits or would incur additional charges.

Installing the `databento` Python package or using `GLBX.MDP3` for futures does not, by itself, establish entitlement to OPRA equity-options data or EQUS.SIP equity data.

## Data-quality gates before a quote can be used

1. Verify the exact dataset, schema, symbol, and entitlement in Databento metadata before requesting data.
2. Preserve both event and receive timestamps where available; normalize to timezone-aware UTC.
3. Reject quotes outside the configured freshness window, future-dated records, invalid/empty sides, crossed markets, zero or negative prices, and missing sizes when size is required.
4. Keep option and underlying timestamps aligned within a configured maximum skew.
5. Preserve raw source, dataset, schema, symbol mapping, request window, and ingest time with every normalized record.
6. Treat OI as a dated statistic; require a strategy-approved maximum age and reject absent values.
7. Do not silently substitute Massive or broker-derived values for a missing Databento value. Any fallback must be explicit, independently timestamped, and pass the same validation.
8. Compare market-data quotes to broker-reported contract identity and executable order preview/quotes when the broker integration is built. Broker fills remain the source of truth for executions.
9. Do not submit an order based only on historical, delayed, or stale data.

## Small-scope verification sequence

1. In the Databento portal, confirm `OPRA.PILLAR` and `EQUS.SIP` are available to the account and check whether each has live access, historical access, and any applicable license or usage charge.
2. Use the existing protected API key only through a local/server secret named `DATABENTO_API_KEY`. Never place the key in GitHub, Obsidian, logs, chat, or a committed .env file.
3. Run a tiny historical smoke test: one liquid underlying (initially SPY), a small set of exact option symbols, one recent completed session, and only definitions, CMBP-1, trades/statistics as required. Check estimated request cost first.
4. If historical access succeeds, run a narrowly scoped live smoke test during market hours for the same underlying and selected options. Confirm real-time timestamps and quote quality; do not send orders.
5. Add the Databento adapter and tests to this isolated branch only. Keep the production Render service and `master` untouched until review and explicit deployment approval.

## Official documentation

- OPRA dataset: https://databento.com/datasets/OPRA.PILLAR
- OPRA feed specification: https://databento.com/docs/datasets/opra-pillar
- Databento equity-options introduction: https://databento.com/docs/examples/options/equity-options-introduction
- US Equities Consolidated SIP dataset: https://databento.com/docs/datasets/equs-sip
- Databento data release notes (EQUS.SIP introduced 2026-12-29): https://databento.com/docs/release-notes/release-notes-data
- Databento historical API: https://databento.com/docs/api-historical
- Databento live API: https://databento.com/docs/api-live
- Massive subscriptions page: https://massive.com/dashboard/subscriptions
