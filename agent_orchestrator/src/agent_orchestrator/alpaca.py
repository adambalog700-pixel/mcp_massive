"""Read-only Alpaca Basic indicative options market-data client.

This module deliberately exposes no Trading API endpoints or order methods.
It can only retrieve a small options-chain snapshot from the Market Data API.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping
from urllib.parse import quote as url_quote

import httpx


MARKET_DATA_BASE_URL = "https://data.alpaca.markets"
PAPER_API_BASE_URL = "https://paper-api.alpaca.markets"
ALLOWED_FEED = "indicative"
_MAX_LIMIT = 20
_SYMBOL_RE = re.compile(r"^[A-Z][A-Z0-9.]{0,9}$")


class AlpacaMarketDataConfigurationError(ValueError):
    """Raised when local Alpaca market-data credentials are missing."""


class AlpacaMarketDataError(RuntimeError):
    """Raised when Alpaca rejects or cannot fulfill a market-data request."""


@dataclass(frozen=True, slots=True)
class AlpacaMarketDataSettings:
    api_key: str
    secret_key: str

    @classmethod
    def from_env(
        cls, env: Mapping[str, str] | None = None
    ) -> "AlpacaMarketDataSettings":
        source = env if env is not None else os.environ
        api_key = source.get("ALPACA_API_KEY", "").strip()
        secret_key = source.get("ALPACA_SECRET_KEY", "").strip()
        if not api_key or not secret_key:
            raise AlpacaMarketDataConfigurationError(
                "Set ALPACA_API_KEY and ALPACA_SECRET_KEY in the local environment"
            )
        if any(ch.isspace() for ch in api_key + secret_key):
            raise AlpacaMarketDataConfigurationError(
                "Alpaca API credentials must not contain whitespace"
            )
        return cls(api_key=api_key, secret_key=secret_key)


@dataclass(frozen=True, slots=True)
class AlpacaIndicativeOptionQuote:
    contract_symbol: str
    bid: Decimal | None
    ask: Decimal | None
    bid_size: int | None
    ask_size: int | None
    quote_timestamp: str | None


@dataclass(frozen=True, slots=True)
class AlpacaUnderlyingQuote:
    symbol: str
    feed: str
    bid: Decimal
    ask: Decimal
    timestamp: str

    @property
    def midpoint(self) -> Decimal:
        return (self.bid + self.ask) / Decimal("2")


@dataclass(frozen=True, slots=True)
class AlpacaOptionContract:
    symbol: str
    option_type: str
    expiration_date: date
    strike_price: Decimal
    tradable: bool
    open_interest: int | None = None
    open_interest_date: date | None = None


@dataclass(frozen=True, slots=True)
class AlpacaOptionChainSnapshot:
    underlying: str
    feed: str
    observed_at: datetime
    quotes: tuple[AlpacaIndicativeOptionQuote, ...]
    request_id: str | None
    underlying_midpoint: Decimal | None = None
    underlying_quote_timestamp: str | None = None
    contracts: tuple[AlpacaOptionContract, ...] = ()

    @property
    def execution_eligible(self) -> bool:
        """Indicative data is never approved for live order decisions."""
        return False

    @property
    def is_consolidated_nbbo(self) -> bool:
        return False


def _optional_decimal(value: Any, field_name: str) -> Decimal | None:
    if value is None:
        return None
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise AlpacaMarketDataError(
            f"Alpaca returned an invalid {field_name} value"
        ) from exc
    if not result.is_finite() or result < 0:
        raise AlpacaMarketDataError(
            f"Alpaca returned an invalid {field_name} value"
        )
    return result


def _optional_int(value: Any, field_name: str) -> int | None:
    if value is None:
        return None
    try:
        result = int(value)
    except (TypeError, ValueError) as exc:
        raise AlpacaMarketDataError(
            f"Alpaca returned an invalid {field_name} value"
        ) from exc
    if result < 0:
        raise AlpacaMarketDataError(
            f"Alpaca returned an invalid {field_name} value"
        )
    return result


class AlpacaIndicativeOptionsClient:
    """Small, read-only client for Alpaca's free indicative options feed."""

    def __init__(
        self,
        settings: AlpacaMarketDataSettings | None = None,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.settings = settings or AlpacaMarketDataSettings.from_env()
        self._transport = transport

    def _headers(self) -> dict[str, str]:
        return {
            "APCA-API-KEY-ID": self.settings.api_key,
            "APCA-API-SECRET-KEY": self.settings.secret_key,
            "Accept": "application/json",
        }

    async def _get_json(
        self,
        url: str,
        params: dict[str, str],
        *,
        purpose: str,
        not_found_is_empty: bool = False,
    ) -> tuple[dict[str, Any], str | None]:
        try:
            async with httpx.AsyncClient(
                transport=self._transport,
                timeout=httpx.Timeout(15.0),
                follow_redirects=False,
            ) as client:
                response = await client.get(url, headers=self._headers(), params=params)
        except httpx.HTTPError as exc:
            raise AlpacaMarketDataError(
                f"Alpaca {purpose} request failed ({type(exc).__name__})"
            ) from exc

        if response.status_code in (401, 403):
            raise AlpacaMarketDataError(
                f"Alpaca rejected {purpose} access (HTTP {response.status_code}). "
                "Check the paper-account credentials and account entitlements."
            )
        if response.status_code == 404 and not_found_is_empty:
            return {}, response.headers.get("X-Request-ID")
        if response.status_code == 429:
            raise AlpacaMarketDataError(
                f"Alpaca rate limit reached during {purpose} (HTTP 429); retry later."
            )
        if response.is_error:
            raise AlpacaMarketDataError(
                f"Alpaca {purpose} request returned HTTP {response.status_code}."
            )
        try:
            payload = response.json()
        except ValueError as exc:
            raise AlpacaMarketDataError(
                f"Alpaca {purpose} response was not valid JSON"
            ) from exc
        if not isinstance(payload, dict):
            raise AlpacaMarketDataError(
                f"Alpaca {purpose} response had an unexpected shape"
            )
        return payload, response.headers.get("X-Request-ID")

    async def get_latest_iex_underlying_quote(
        self, underlying: str = "SPY"
    ) -> AlpacaUnderlyingQuote:
        normalized = underlying.strip().upper()
        if not _SYMBOL_RE.fullmatch(normalized):
            raise ValueError("underlying must be a simple US ticker symbol")
        payload, _request_id = await self._get_json(
            f"{MARKET_DATA_BASE_URL}/v2/stocks/{normalized}/quotes/latest",
            {"feed": "iex"},
            purpose="IEX underlying quote",
        )
        raw_quote = payload.get("quote")
        if not isinstance(raw_quote, dict):
            raise AlpacaMarketDataError(
                "Alpaca did not return a latest IEX underlying quote"
            )
        bid = _optional_decimal(raw_quote.get("bp"), "underlying bid")
        ask = _optional_decimal(raw_quote.get("ap"), "underlying ask")
        timestamp = raw_quote.get("t")
        if bid is None or ask is None or bid <= 0 or ask <= 0 or ask < bid:
            raise AlpacaMarketDataError(
                "Alpaca IEX underlying quote is missing, zero, or crossed"
            )
        if not isinstance(timestamp, str) or not timestamp.strip():
            raise AlpacaMarketDataError(
                "Alpaca IEX underlying quote has no timestamp"
            )
        return AlpacaUnderlyingQuote(
            symbol=normalized,
            feed="iex",
            bid=bid,
            ask=ask,
            timestamp=timestamp,
        )

    async def get_active_option_contracts(
        self,
        underlying: str,
        *,
        expiration_date_gte: date,
        expiration_date_lte: date,
        strike_price_gte: Decimal,
        strike_price_lte: Decimal,
        limit: int = 1000,
    ) -> tuple[AlpacaOptionContract, ...]:
        """Read option-contract metadata from the paper API; this endpoint is GET-only."""
        normalized = underlying.strip().upper()
        if not _SYMBOL_RE.fullmatch(normalized):
            raise ValueError("underlying must be a simple US ticker symbol")
        if expiration_date_lte < expiration_date_gte:
            raise ValueError("expiration_date_lte must be >= expiration_date_gte")
        if strike_price_gte <= 0 or strike_price_lte < strike_price_gte:
            raise ValueError("invalid strike-price bounds")
        if not 1 <= limit <= 1000:
            raise ValueError("limit must be between 1 and 1000")

        params = {
            "underlying_symbols": normalized,
            "status": "active",
            "expiration_date_gte": expiration_date_gte.isoformat(),
            "expiration_date_lte": expiration_date_lte.isoformat(),
            "strike_price_gte": str(strike_price_gte),
            "strike_price_lte": str(strike_price_lte),
            "limit": str(limit),
        }
        payload, _request_id = await self._get_json(
            f"{PAPER_API_BASE_URL}/v2/options/contracts",
            params,
            purpose="read-only option contract discovery",
        )
        if payload.get("next_page_token"):
            raise AlpacaMarketDataError(
                "The bounded contract query returned another page; narrow the DTE "
                "or strike window before proceeding."
            )
        raw_contracts = payload.get("option_contracts")
        if not isinstance(raw_contracts, list):
            raise AlpacaMarketDataError(
                "Alpaca response did not contain an option_contracts list"
            )

        contracts: list[AlpacaOptionContract] = []
        for raw in raw_contracts:
            if not isinstance(raw, dict):
                continue
            symbol = raw.get("symbol")
            option_type = raw.get("type")
            try:
                strike = Decimal(str(raw.get("strike_price")))
                exp_date = date.fromisoformat(str(raw.get("expiration_date")))
            except (InvalidOperation, ValueError):
                continue
            if (
                not isinstance(symbol, str)
                or not symbol
                or option_type not in {"call", "put"}
                or raw.get("status") != "active"
                or raw.get("tradable") is not True
                or not strike.is_finite()
                or strike <= 0
            ):
                continue
            if not expiration_date_gte <= exp_date <= expiration_date_lte:
                continue
            if not strike_price_gte <= strike <= strike_price_lte:
                continue
            open_interest = _optional_int(
                raw.get("open_interest"), "open interest"
            )
            raw_open_interest_date = raw.get("open_interest_date")
            if raw_open_interest_date is None or str(raw_open_interest_date).strip() == "":
                open_interest_date = None
            else:
                try:
                    open_interest_date = date.fromisoformat(
                        str(raw_open_interest_date)
                    )
                except ValueError as exc:
                    raise AlpacaMarketDataError(
                        "Alpaca returned an invalid open-interest date"
                    ) from exc

            contracts.append(
                AlpacaOptionContract(
                    symbol=symbol,
                    option_type=option_type,
                    expiration_date=exp_date,
                    strike_price=strike,
                    tradable=True,
                    open_interest=open_interest,
                    open_interest_date=open_interest_date,
                )
            )
        return tuple(contracts)

    async def get_option_open_interest_metadata(
        self, contract_symbol: str
    ) -> tuple[int | None, date | None]:
        """Retry missing open-interest metadata via Alpaca's single-contract GET."""
        normalized = contract_symbol.strip().upper()
        if not normalized or not re.fullmatch(r"[A-Z0-9]{6,24}", normalized):
            raise ValueError("contract_symbol must be a valid option symbol")

        payload, _request_id = await self._get_json(
            f"{PAPER_API_BASE_URL}/v2/options/contracts/{url_quote(normalized, safe='')}",
            {},
            purpose="single-contract open-interest metadata lookup",
            not_found_is_empty=True,
        )
        if not payload:
            return None, None
        if payload.get("symbol") != normalized:
            raise AlpacaMarketDataError(
                "Alpaca returned a different contract for the metadata lookup"
            )

        open_interest = _optional_int(
            payload.get("open_interest"), "open interest"
        )
        raw_date = payload.get("open_interest_date")
        if raw_date is None or str(raw_date).strip() == "":
            open_interest_date = None
        else:
            try:
                open_interest_date = date.fromisoformat(str(raw_date))
            except ValueError as exc:
                raise AlpacaMarketDataError(
                    "Alpaca returned an invalid open-interest date"
                ) from exc

        return open_interest, open_interest_date

    async def get_selected_option_snapshots(
        self,
        underlying: str,
        contracts: tuple[AlpacaOptionContract, ...],
    ) -> AlpacaOptionChainSnapshot:
        """Fetch indicative snapshots for an explicit, bounded list of contracts."""
        if not contracts:
            raise ValueError("at least one option contract is required")
        if len(contracts) > 100:
            raise ValueError("at most 100 option contracts can be requested")
        symbols = [contract.symbol for contract in contracts]
        if len(set(symbols)) != len(symbols):
            raise ValueError("option contract symbols must be unique")
        params = {
            "symbols": ",".join(symbols),
            "feed": ALLOWED_FEED,
            "limit": str(min(1000, len(symbols) * 3)),
        }
        payload, request_id = await self._get_json(
            f"{MARKET_DATA_BASE_URL}/v1beta1/options/snapshots",
            params,
            purpose="indicative option snapshots",
        )
        raw_snapshots = payload.get("snapshots")
        if not isinstance(raw_snapshots, dict):
            raise AlpacaMarketDataError(
                "Alpaca response did not contain an options snapshots object"
            )
        allowed_symbols = {contract.symbol for contract in contracts}
        quotes: list[AlpacaIndicativeOptionQuote] = []
        for symbol, raw_snapshot in raw_snapshots.items():
            if symbol not in allowed_symbols or not isinstance(raw_snapshot, dict):
                continue
            raw_quote = raw_snapshot.get("latestQuote") or {}
            if not isinstance(raw_quote, dict):
                raw_quote = {}
            quotes.append(
                AlpacaIndicativeOptionQuote(
                    contract_symbol=symbol,
                    bid=_optional_decimal(raw_quote.get("bp"), "bid"),
                    ask=_optional_decimal(raw_quote.get("ap"), "ask"),
                    bid_size=_optional_int(raw_quote.get("bs"), "bid size"),
                    ask_size=_optional_int(raw_quote.get("as"), "ask size"),
                    quote_timestamp=raw_quote.get("t"),
                )
            )
        if not quotes:
            raise AlpacaMarketDataError(
                "Alpaca returned no snapshots for the selected option contracts"
            )
        return AlpacaOptionChainSnapshot(
            underlying=underlying.strip().upper(),
            feed=ALLOWED_FEED,
            observed_at=datetime.now(timezone.utc),
            quotes=tuple(quotes),
            request_id=request_id,
            contracts=contracts,
        )

    async def get_near_the_money_option_snapshots(
        self,
        underlying: str = "SPY",
        *,
        min_dte: int = 14,
        max_dte: int = 45,
        per_side: int = 3,
        as_of: date | None = None,
    ) -> AlpacaOptionChainSnapshot:
        """Select near-ATM active calls/puts with bounded DTE and fetch exact quotes."""
        if min_dte < 1 or max_dte < min_dte:
            raise ValueError("invalid DTE range")
        if not 1 <= per_side <= 5:
            raise ValueError("per_side must be between 1 and 5")

        today = as_of or datetime.now(ZoneInfo("America/New_York")).date()
        underlying_quote = await self.get_latest_iex_underlying_quote(underlying)
        spot = underlying_quote.midpoint
        start_date = today + timedelta(days=min_dte)
        end_date = today + timedelta(days=max_dte)
        # Restrict the contract catalog query to strikes within 2.5% of IEX midpoint.
        low_strike = (spot * Decimal("0.975")).quantize(Decimal("0.01"))
        high_strike = (spot * Decimal("1.025")).quantize(Decimal("0.01"))
        contracts = await self.get_active_option_contracts(
            underlying,
            expiration_date_gte=start_date,
            expiration_date_lte=end_date,
            strike_price_gte=low_strike,
            strike_price_lte=high_strike,
            limit=1000,
        )
        if not contracts:
            raise AlpacaMarketDataError(
                "No active option contracts matched the selected DTE and strike range"
            )

        selected: list[AlpacaOptionContract] = []
        target_dte = (min_dte + max_dte) // 2
        for option_type in ("call", "put"):
            closest_by_expiration: dict[date, AlpacaOptionContract] = {}
            for contract in contracts:
                if contract.option_type != option_type:
                    continue
                existing = closest_by_expiration.get(contract.expiration_date)
                if (
                    existing is None
                    or abs(contract.strike_price - spot)
                    < abs(existing.strike_price - spot)
                ):
                    closest_by_expiration[contract.expiration_date] = contract
            ordered = sorted(
                closest_by_expiration.values(),
                key=lambda item: (
                    abs((item.expiration_date - today).days - target_dte),
                    abs(item.strike_price - spot),
                    item.expiration_date,
                ),
            )
            selected.extend(ordered[:per_side])

        if not selected:
            raise AlpacaMarketDataError(
                "No active call/put contracts were found in the requested range"
            )

        # The list endpoint may omit OI for individual contracts. Retry only
        # those missing records through Alpaca's read-only single-contract GET.
        enriched: list[AlpacaOptionContract] = []
        for contract in selected:
            if contract.open_interest is None or contract.open_interest_date is None:
                open_interest, open_interest_date = (
                    await self.get_option_open_interest_metadata(contract.symbol)
                )
                if open_interest is not None or open_interest_date is not None:
                    contract = AlpacaOptionContract(
                        symbol=contract.symbol,
                        option_type=contract.option_type,
                        expiration_date=contract.expiration_date,
                        strike_price=contract.strike_price,
                        tradable=contract.tradable,
                        open_interest=open_interest,
                        open_interest_date=open_interest_date,
                    )
            enriched.append(contract)
        selected = enriched

        result = await self.get_selected_option_snapshots(
            underlying, tuple(selected)
        )
        return AlpacaOptionChainSnapshot(
            underlying=underlying.strip().upper(),
            feed=result.feed,
            observed_at=result.observed_at,
            quotes=result.quotes,
            request_id=result.request_id,
            underlying_midpoint=spot,
            underlying_quote_timestamp=underlying_quote.timestamp,
            contracts=tuple(selected),
        )

    async def get_option_chain_snapshot(
        self, underlying: str = "SPY", *, limit: int = 5
    ) -> AlpacaOptionChainSnapshot:
        """Fetch at most 20 indicative option snapshots for one underlying."""
        normalized = underlying.strip().upper()
        if not _SYMBOL_RE.fullmatch(normalized):
            raise ValueError("underlying must be a simple US ticker symbol")
        if not 1 <= limit <= _MAX_LIMIT:
            raise ValueError(f"limit must be between 1 and {_MAX_LIMIT}")

        headers = {
            "APCA-API-KEY-ID": self.settings.api_key,
            "APCA-API-SECRET-KEY": self.settings.secret_key,
            "Accept": "application/json",
        }
        params = {"feed": ALLOWED_FEED, "limit": str(limit)}
        url = f"{MARKET_DATA_BASE_URL}/v1beta1/options/snapshots/{normalized}"

        try:
            async with httpx.AsyncClient(
                transport=self._transport,
                timeout=httpx.Timeout(15.0),
                follow_redirects=False,
            ) as client:
                response = await client.get(url, headers=headers, params=params)
        except httpx.HTTPError as exc:
            raise AlpacaMarketDataError(
                f"Alpaca market-data request failed ({type(exc).__name__})"
            ) from exc

        if response.status_code in (401, 403):
            raise AlpacaMarketDataError(
                f"Alpaca rejected market-data access (HTTP {response.status_code}). "
                "Check that the paper-account key pair is correct and that the "
                "account is entitled to the indicative options feed."
            )
        if response.status_code == 429:
            raise AlpacaMarketDataError(
                "Alpaca rate limit reached (HTTP 429); retry later."
            )
        if response.is_error:
            raise AlpacaMarketDataError(
                f"Alpaca market-data request returned HTTP {response.status_code}."
            )

        try:
            payload = response.json()
        except ValueError as exc:
            raise AlpacaMarketDataError(
                "Alpaca returned a response that was not valid JSON"
            ) from exc

        raw_snapshots = payload.get("snapshots")
        if not isinstance(raw_snapshots, dict):
            raise AlpacaMarketDataError(
                "Alpaca response did not contain an options snapshots object"
            )

        quotes: list[AlpacaIndicativeOptionQuote] = []
        for symbol, raw_snapshot in list(raw_snapshots.items())[:limit]:
            if not isinstance(symbol, str) or not isinstance(raw_snapshot, dict):
                continue
            raw_quote = raw_snapshot.get("latestQuote") or {}
            if not isinstance(raw_quote, dict):
                raw_quote = {}
            quotes.append(
                AlpacaIndicativeOptionQuote(
                    contract_symbol=symbol,
                    bid=_optional_decimal(raw_quote.get("bp"), "bid"),
                    ask=_optional_decimal(raw_quote.get("ap"), "ask"),
                    bid_size=_optional_int(raw_quote.get("bs"), "bid size"),
                    ask_size=_optional_int(raw_quote.get("as"), "ask size"),
                    quote_timestamp=raw_quote.get("t"),
                )
            )

        return AlpacaOptionChainSnapshot(
            underlying=normalized,
            feed=ALLOWED_FEED,
            observed_at=datetime.now(timezone.utc),
            quotes=tuple(quotes),
            request_id=response.headers.get("X-Request-ID"),
        )
