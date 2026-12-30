from __future__ import annotations

import asyncio
from decimal import Decimal

import httpx
import pytest

from agent_orchestrator.alpaca import (
    AlpacaIndicativeOptionsClient,
    AlpacaMarketDataConfigurationError,
    AlpacaMarketDataError,
    AlpacaMarketDataSettings,
)


def settings():
    return AlpacaMarketDataSettings(api_key="paper-key", secret_key="paper-secret")


def test_settings_require_both_credentials():
    with pytest.raises(AlpacaMarketDataConfigurationError):
        AlpacaMarketDataSettings.from_env({"ALPACA_API_KEY": "key"})


def test_snapshot_requests_indicative_feed_and_parses_quotes():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.url.host == "data.alpaca.markets"
        assert request.url.path == "/v1beta1/options/snapshots/SPY"
        assert request.url.params["feed"] == "indicative"
        assert request.url.params["limit"] == "2"
        assert request.headers["APCA-API-KEY-ID"] == "paper-key"
        assert request.headers["APCA-API-SECRET-KEY"] == "paper-secret"
        return httpx.Response(
            200,
            headers={"X-Request-ID": "test-request-id"},
            json={
                "snapshots": {
                    "SPY270115C00600000": {
                        "latestQuote": {
                            "bp": 1.2, "ap": 1.3, "bs": 4, "as": 5,
                            "t": "2026-12-30T15:00:00Z",
                        }
                    },
                    "SPY270115P00590000": {"latestQuote": {}},
                }
            },
        )

    client = AlpacaIndicativeOptionsClient(
        settings(), transport=httpx.MockTransport(handler)
    )
    result = asyncio.run(client.get_option_chain_snapshot("spy", limit=2))
    assert result.underlying == "SPY"
    assert result.feed == "indicative"
    assert len(result.quotes) == 2
    assert result.quotes[0].bid == Decimal("1.2")
    assert result.quotes[0].ask == Decimal("1.3")
    assert result.quotes[0].bid_size == 4
    assert result.request_id == "test-request-id"
    assert result.is_consolidated_nbbo is False
    assert result.execution_eligible is False


@pytest.mark.parametrize("status", [401, 403])
def test_auth_and_entitlement_errors_are_clear_and_do_not_expose_credentials(status):
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json={"message": "not authorized"})

    client = AlpacaIndicativeOptionsClient(
        settings(), transport=httpx.MockTransport(handler)
    )
    with pytest.raises(AlpacaMarketDataError) as exc:
        asyncio.run(client.get_option_chain_snapshot())
    assert f"HTTP {status}" in str(exc.value)
    assert "paper-secret" not in str(exc.value)


def test_invalid_underlying_and_oversized_limit_rejected_before_request():
    client = AlpacaIndicativeOptionsClient(settings())
    with pytest.raises(ValueError):
        asyncio.run(client.get_option_chain_snapshot("SPY?bad=1"))
    with pytest.raises(ValueError):
        asyncio.run(client.get_option_chain_snapshot("SPY", limit=21))
