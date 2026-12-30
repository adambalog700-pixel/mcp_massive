"""Read-only Alpaca Basic indicative options market-data client.

This module deliberately exposes no Trading API endpoints or order methods.
It can only retrieve a small options-chain snapshot from the Market Data API.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping

import httpx


MARKET_DATA_BASE_URL = "https://data.alpaca.markets"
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
class AlpacaOptionChainSnapshot:
    underlying: str
    feed: str
    observed_at: datetime
    quotes: tuple[AlpacaIndicativeOptionQuote, ...]
    request_id: str | None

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
