# Massive Data Entitlement Diagnostic

Checked against Massive's current individual pricing and knowledge-base documentation on 2026-12-30. This document is diagnostic only; it does not recommend purchasing a plan.

## Render log evidence

The existing Render service produced HTTP 403 responses for:

- `/v3/snapshot/options/SPY` — an Options product endpoint.
- `/v2/aggs/ticker/SPY/range/1/minute/...` — a Stocks product endpoint because SPY is an ETF.
- `/v2/last/trade/SPY` — a Stocks product endpoint.

The current Render log excerpts contain the HTTP status and path, but not the full Massive response body. Therefore the precise reason (missing product, insufficient tier, or data-timeframe restriction) is not proven from logs alone.

## Product mapping from Massive documentation

| Request | Entitlement checked |
|---|---|
| Option contract / option chain snapshot | Options |
| `/v3/snapshot/options/{underlying}` | Options |
| SPY stock/ETF aggregates | Stocks |
| `/v2/last/trade/SPY` | Stocks |
| `underlying_asset.price` returned inside an options snapshot | Stocks plan, separately from Options |

Massive applies entitlements by product, not account-wide. A key with Options access does not thereby gain Stocks access, and SPY is classified as a stock/ETF for these endpoints.

## Snapshot fields and tiers

Massive's individual plan documentation states:

- Basic does not include snapshot endpoints.
- Starter and higher include snapshot endpoints and delayed data.
- Starter does not include last-trade or last-quote fields.
- Developer adds trades.
- Advanced adds quotes and real-time data.
- The underlying asset's price in an options snapshot is still controlled by the Stocks plan.

The strategy's deterministic liquidity checks need usable bid/ask quotes; a snapshot without quote fields must not be treated as if it had a live bid/ask.

## Diagnostic interpretation of the observed 403s

1. Options snapshot 403: first verify that the account has an Options product subscription at a tier that includes snapshots (Starter or higher). If the Options product is absent or Basic only, this endpoint is not covered.
2. SPY minute aggregates 403: verify Stocks product access and the historical/delayed timeframe of the requested bar. Basic is end-of-day; Starter and higher include delayed intraday data.
3. SPY last-trade 403: verify that the Stocks tier includes trades (Developer or Advanced under the current individual plan matrix).

These are the likely entitlement checks, not a definitive diagnosis, because the full API response body has not yet been captured.

## Safe verification steps

1. Open https://massive.com/dashboard/subscriptions and inspect the subscribed product and tier for both **Options** and **Stocks**.
2. Do not regenerate the API key just to change entitlements. Massive says product subscriptions attach to the account and apply to existing keys.
3. In a controlled test, call one Options snapshot, one delayed SPY aggregate inside the Stocks tier's permitted timeframe, and one SPY last-trade request. Preserve each full error body (redacting any key) to distinguish product access from data-timeframe restrictions.
4. Do not alter Render secrets or upgrade a paid plan until the exact required data fields and available subscription are confirmed.

See [DATA_SOURCE_MATRIX.md](DATA_SOURCE_MATRIX.md) for the full source-of-truth mapping, including Databento OPRA and US equity data, Robinhood account state, and the NQ futures separation.

## Source references

- Massive explanation of product-level authorization and endpoint-to-product mapping: https://massive.com/knowledge-base/article/why-am-i-not-authorized-when-attempting-to-connect-to-massives-websockets
- Massive snapshot field and plan behavior: https://massive.com/knowledge-base/article/does-massive-have-an-endpoint-that-returns-the-latest-trades-quotes-and-aggregates-in-one-request
- Current individual pricing: https://massive.com/pricing?frequency=Monthly&product=options
