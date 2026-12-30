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

def test_near_the_money_scan_uses_iex_reference_filters_contracts_and_requests_exact_symbols():
    from datetime import date

    request_paths = []

    def handler(request: httpx.Request) -> httpx.Response:
        request_paths.append(request.url.path)
        assert request.headers["APCA-API-KEY-ID"] == "paper-key"
        assert request.headers["APCA-API-SECRET-KEY"] == "paper-secret"

        if request.url.path == "/v2/stocks/SPY/quotes/latest":
            assert request.url.params["feed"] == "iex"
            return httpx.Response(
                200,
                json={
                    "quote": {
                        "bp": 699.9,
                        "ap": 700.1,
                        "t": "2026-12-30T15:00:00Z",
                    }
                },
            )

        if request.url.path == "/v2/options/contracts":
            assert request.url.host == "paper-api.alpaca.markets"
            assert request.url.params["underlying_symbols"] == "SPY"
            assert request.url.params["status"] == "active"
            assert request.url.params["expiration_date_gte"] == "2027-01-13"
            assert request.url.params["expiration_date_lte"] == "2027-02-13"
            assert request.url.params["strike_price_gte"] == "682.50"
            assert request.url.params["strike_price_lte"] == "717.50"
            return httpx.Response(
                200,
                json={
                    "option_contracts": [
                        {
                            "symbol": "SPY270115C00700000",
                            "type": "call",
                            "strike_price": "700",
                            "expiration_date": "2027-01-15",
                            "status": "active",
                            "tradable": True,
                            "open_interest": "1200",
                            "open_interest_date": "2026-12-29",
                        },
                        {
                            "symbol": "SPY270115P00700000",
                            "type": "put",
                            "strike_price": "700",
                            "expiration_date": "2027-01-15",
                            "status": "active",
                            "tradable": True,
                        },
                        {
                            "symbol": "SPY270122C00700000",
                            "type": "call",
                            "strike_price": "700",
                            "expiration_date": "2027-01-22",
                            "status": "active",
                            "tradable": True,
                        },
                        {
                            "symbol": "SPY270122P00700000",
                            "type": "put",
                            "strike_price": "700",
                            "expiration_date": "2027-01-22",
                            "status": "active",
                            "tradable": True,
                            "open_interest": "1200",
                            "open_interest_date": "2026-12-29",
                        },
                        {
                            "symbol": "SPY261230C00700000",
                            "type": "call",
                            "strike_price": "700",
                            "expiration_date": "2026-12-30",
                            "status": "active",
                            "tradable": True,
                        },
                    ]
                },
            )

        if request.url.path == "/v2/options/contracts/SPY270122C00700000":
            assert request.method == "GET"
            assert request.url.host == "paper-api.alpaca.markets"
            return httpx.Response(
                200,
                json={
                    "symbol": "SPY270122C00700000",
                    "open_interest": "1234",
                    "open_interest_date": "2026-12-29",
                },
            )

        if request.url.path == "/v1beta1/options/snapshots":
            assert request.url.host == "data.alpaca.markets"
            assert request.url.params["feed"] == "indicative"
            requested = set(request.url.params["symbols"].split(","))
            assert requested == {
                "SPY270122C00700000",
                "SPY270122P00700000",
            }
            return httpx.Response(
                200,
                headers={"X-Request-ID": "bounded-options-test"},
                json={
                    "snapshots": {
                        "SPY270122C00700000": {
                            "latestQuote": {
                                "bp": 4.1, "ap": 4.3, "bs": 10, "as": 12,
                                "t": "2026-12-30T15:00:02Z",
                            }
                        },
                        "SPY270122P00700000": {
                            "latestQuote": {
                                "bp": 3.9, "ap": 4.1, "bs": 8, "as": 9,
                                "t": "2026-12-30T15:00:02Z",
                            }
                        },
                    }
                },
            )

        raise AssertionError(f"Unexpected request: {request.url}")

    client = AlpacaIndicativeOptionsClient(
        settings(), transport=httpx.MockTransport(handler)
    )
    result = asyncio.run(
        client.get_near_the_money_option_snapshots(
            "SPY",
            min_dte=14,
            max_dte=45,
            per_side=1,
            as_of=date(2026, 12, 30),
        )
    )

    assert request_paths == [
        "/v2/stocks/SPY/quotes/latest",
        "/v2/options/contracts",
        "/v2/options/contracts/SPY270122C00700000",
        "/v1beta1/options/snapshots",
    ]
    assert result.underlying_midpoint == Decimal("700.0")
    assert result.feed == "indicative"
    assert result.is_consolidated_nbbo is False
    assert result.execution_eligible is False
    assert {item.option_type for item in result.contracts} == {"call", "put"}
    assert all(item.expiration_date == date(2027, 1, 22) for item in result.contracts)
    oi_by_symbol = {item.symbol: item for item in result.contracts}
    assert oi_by_symbol["SPY270122C00700000"].open_interest == 1234
    assert oi_by_symbol["SPY270122P00700000"].open_interest == 1200
    assert all(item.open_interest_date == date(2026, 12, 29) for item in result.contracts)
    assert len(result.quotes) == 2
    assert result.request_id == "bounded-options-test"


def test_near_the_money_scan_rejects_invalid_iex_quote():
    from datetime import date

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"quote": {"bp": 0, "ap": 0, "t": "2026-12-30T15:00:00Z"}},
        )

    client = AlpacaIndicativeOptionsClient(
        settings(), transport=httpx.MockTransport(handler)
    )
    with pytest.raises(AlpacaMarketDataError, match="missing, zero, or crossed"):
        asyncio.run(
            client.get_near_the_money_option_snapshots(
                "SPY", as_of=date(2026, 12, 30)
            )
        )



def test_single_contract_open_interest_lookup_returns_missing_as_unknown():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.url.path == "/v2/options/contracts/SPY270205C00729000"
        return httpx.Response(200, json={"symbol": "SPY270205C00729000"})

    client = AlpacaIndicativeOptionsClient(
        settings(), transport=httpx.MockTransport(handler)
    )
    result = asyncio.run(
        client.get_option_open_interest_metadata("SPY270205C00729000")
    )
    assert result == (None, None)


def test_single_contract_open_interest_lookup_tolerates_contract_not_found():
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"message": "not found"})

    client = AlpacaIndicativeOptionsClient(
        settings(), transport=httpx.MockTransport(handler)
    )
    result = asyncio.run(
        client.get_option_open_interest_metadata("SPY270205C00729000")
    )
    assert result == (None, None)
