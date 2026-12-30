# Alpaca Basic Market-Data Integration — v0.1 Plan

Last reviewed: 2026-12-30

## Purpose

Use Alpaca Basic as a zero-monthly-cost market-data source for engineering, feed ingestion, monitoring, and paper/shadow development. Alpaca is not the intended execution broker for this project. Robinhood remains the intended execution venue, subject to a future separately reviewed adapter.

## Verified Basic-plan capabilities

According to Alpaca's current Market Data API documentation:

- Basic is listed at $0/month.
- Equities: real-time IEX feed only, 30 WebSocket symbols, historical endpoints limited to the latest 15 minutes.
- Options: indicative pricing feed, up to 200 quote subscriptions, historical endpoints limited to the latest 15 minutes.
- The indicative options feed is derived from OPRA; quotes are modified and are not actual OPRA consolidated quotes. Indicative trades are delayed by 15 minutes.
- OPRA feed access requires a paid subscription.
- Market-data APIs support REST and WebSocket. The options WebSocket uses MessagePack framing.

A crucial account-type caveat: Alpaca's Paper Trading documentation says a "Paper Only Account" is entitled only to IEX market data. The general Basic-plan page lists indicative options data for Basic accounts, including paper/live plans. Therefore, do not assume every paper-only signup has options indicative access. Verify with a tiny authenticated read-only options request before building around it.

## What this source is and is not suitable for

Suitable:
- Proving the API connectivity and feed ingestion pipeline.
- Contract-symbol discovery / chain exploration where the account's endpoint access permits.
- Testing normalization, timestamp parsing, reconnect logic, data-quality flags, monitoring, dashboards and audit logging.
- Development-time option scanning and non-executable shadow signals, clearly labeled INDICATIVE.
- Stock context from IEX, clearly labeled IEX and not consolidated NBBO.

Not suitable:
- Treating modified indicative quotes as actual OPRA NBBO.
- Claiming the IEX feed represents the consolidated US stock/ETF market.
- Reliable historical option backtests outside the latest-15-minute Basic window.
- Sending live orders or passing the live-order risk gate solely on Alpaca Basic data.
- Inferring fills, queue position, or executable prices from indicative quotes.

## Planned read-only implementation

1. Read one latest SPY underlying quote from the Market Data API using `feed=iex`; use it only as a clearly labeled reference for selecting near-the-money strikes, not as consolidated NBBO.
2. Use the read-only `GET /v2/options/contracts` endpoint on the paper API to discover active SPY contracts with a bounded 14–45 calendar-day expiration range and a narrow strike interval around the IEX midpoint. This is a contract-reference GET request, not an order endpoint.
3. Select a small, balanced set of calls and puts around the underlying midpoint, then request exact contract symbols from `GET /v1beta1/options/snapshots?symbols=...&feed=indicative`.
4. Confirm contract symbols, expiration dates, DTE, strikes, quote timestamps, bid/ask values, sizes, and response feed source. Do not use the first arbitrary contracts returned by a whole-chain snapshot as a strategy candidate set.
5. Keep the adapter GET-only. Do not include order submit, replace, cancel, account mutation, or generic write methods.
6. Add a WebSocket consumer for the indicative options quote channel only after REST has passed; respect the 200-quote Basic limit and reconnect/backoff requirements.
7. Normalize all timestamps to UTC and store provider/feed labels. A normalized quote must retain `provider=alpaca`, `feed=indicative`, `is_consolidated_nbbo=false`, and `execution_eligible=false`.
8. The risk gate must reject any quote marked indicative or non-consolidated for live execution. It may be used in explicitly labeled development/shadow cycles.
9. Keep Alpaca API credentials in environment secrets named `ALPACA_API_KEY` and `ALPACA_SECRET_KEY`. Never commit them, store them in Obsidian, paste them into chat, print them in logs, or place them in GitHub.

## Current account and authentication path

The connected browser dashboard was inspected on 2026-12-30 and shows an active Paper Trading account. The page at `https://app.alpaca.markets/connect` is the Alpaca Connect app marketplace (Marketplace / Connected Apps / My Developed Apps), not the personal API-key setup page.

For this private, single-user development project, do **not** register an Alpaca Connect OAuth app. OAuth app registration is intended for developers building an app/service that connects end users' Alpaca brokerage accounts and is subject to Alpaca's app registration/approval requirements. Use the paper account's own API key ID and secret for our server-side market-data calls instead.

The Market Data getting-started guide directs users to the Alpaca dashboard's API Keys section and Generate New Keys. Generate keys while the Paper Trading account is selected. The paper key pair is different from live credentials. Use those credentials only for the paper account, and keep trading/order endpoints out of the Alpaca adapter.

## Account setup

- Create/sign in to an Alpaca account at https://app.alpaca.markets/signup.
- Use a paper-trading account for development; do not fund an account or enable real trading to test this market-data adapter.
- In the dashboard, open API Keys and generate the credentials for the correct paper account. Alpaca documents the dashboard's API Keys panel as the place to generate credentials.
- Store the key pair locally in a gitignored `.env` file for local testing or in a secure secret manager for hosting. Do not send the values to ChatGPT.
- First test the market-data REST endpoint only; do not connect Alpaca order endpoints or add an Alpaca order tool.

If the signup flow offers only a "Paper Only Account", its docs explicitly promise IEX market data only. In that case, create it only if the user is comfortable with a stock-IEX connectivity test, then separately verify whether its API credentials can access the options `indicative` feed. Do not assume access based solely on the Basic-plan marketing table.

## Optional future alternative: IBKR data

IBKR's current published OPRA price is $1.50/month for non-professional subscribers, but it is not a zero-cost shortcut. IBKR API market-data documentation says an opened IBKR Pro account is required and states a $500 account-equity requirement in addition to subscription fees. The user should not open or fund an IBKR account solely for this project until Alpaca's free feed has been tested and the need for consolidated live data is proven. Any market-data use for an automated external broker workflow must also be checked against the relevant exchange and broker licensing terms.

## Documentation

- Alpaca Market Data subscription plans: https://docs.alpaca.markets/us/v1.1/docs/about-market-data-api
- Historical options data and source differences: https://docs.alpaca.markets/us/docs/historical-option-data
- Real-time options WebSocket: https://docs.alpaca.markets/us/docs/real-time-option-data
- Option-contract discovery endpoint: https://docs.alpaca.markets/us/v1.1/reference/get-options-contracts
- Option-chain endpoint: https://docs.alpaca.markets/us/reference/optionchain
- Exact-symbol options snapshots: https://docs.alpaca.markets/us/reference/optionsnapshots
- Latest IEX stock quote: https://docs.alpaca.markets/us/reference/stocklatestquotes-1
- Latest option quotes: https://docs.alpaca.markets/us/reference/optionlatestquotes
- Alpaca paper trading and Paper Only account data limitation: https://docs.alpaca.markets/us/docs/paper-trading
- Alpaca API key setup: https://docs.alpaca.markets/us/docs/getting-started-with-alpaca-market-data
- IBKR market-data API requirements: https://www.interactivebrokers.com/docs/market-data/requirements
- IBKR non-professional U.S. options price: https://www.interactivebrokers.com/support/faq/content/market-data-package-need-see-35797042
