"""Normalize provider snapshots and attach explicit market-data quality labels.

This layer does not create orders or declare Alpaca indicative quotes executable.
It preserves incomplete records with blocking quality reasons so callers can
audit why a quote should not be used.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal

from .alpaca import AlpacaOptionChainSnapshot


@dataclass(frozen=True, slots=True)
class MarketDataQualityPolicy:
    """Quality limits for quote normalization; these are not trading limits."""

    max_quote_age_seconds: int = 30
    max_future_skew_seconds: int = 5
    min_displayed_size: int = 1
    max_spread_fraction: Decimal = Decimal("0.15")

    def __post_init__(self) -> None:
        if self.max_quote_age_seconds < 0:
            raise ValueError("max_quote_age_seconds cannot be negative")
        if self.max_future_skew_seconds < 0:
            raise ValueError("max_future_skew_seconds cannot be negative")
        if self.min_displayed_size < 0:
            raise ValueError("min_displayed_size cannot be negative")
        if (
            not self.max_spread_fraction.is_finite()
            or self.max_spread_fraction <= 0
            or self.max_spread_fraction > 1
        ):
            raise ValueError("max_spread_fraction must be in (0, 1]")


@dataclass(frozen=True, slots=True)
class NormalizedOptionQuote:
    provider: str
    feed: str
    underlying: str
    symbol: str
    option_type: str
    expiration_date: date
    strike: Decimal
    bid: Decimal | None
    ask: Decimal | None
    bid_size: int | None
    ask_size: int | None
    quote_timestamp: datetime | None
    observed_at: datetime
    request_id: str | None
    is_consolidated_nbbo: bool
    quote_quality_passed: bool
    execution_eligible: bool
    quality_issues: tuple[str, ...]
    open_interest: int | None = None
    open_interest_date: date | None = None

    @property
    def midpoint(self) -> Decimal | None:
        if self.bid is None or self.ask is None or self.bid <= 0 or self.ask <= 0:
            return None
        return (self.bid + self.ask) / Decimal("2")

    @property
    def spread_fraction(self) -> Decimal | None:
        midpoint = self.midpoint
        if midpoint is None or self.bid is None or self.ask is None:
            return None
        return (self.ask - self.bid) / midpoint


@dataclass(frozen=True, slots=True)
class NormalizedMarketDataBatch:
    provider: str
    feed: str
    underlying: str
    observed_at: datetime
    underlying_reference_feed: str | None
    underlying_midpoint: Decimal | None
    underlying_quote_timestamp: str | None
    request_id: str | None
    quotes: tuple[NormalizedOptionQuote, ...]
    missing_snapshot_symbols: tuple[str, ...]
    unmatched_snapshot_symbols: tuple[str, ...]
    duplicate_snapshot_symbols: tuple[str, ...]

    @property
    def quote_quality_passed_count(self) -> int:
        return sum(quote.quote_quality_passed for quote in self.quotes)

    @property
    def quality_passed(self) -> bool:
        return (
            bool(self.quotes)
            and self.quote_quality_passed_count == len(self.quotes)
            and not self.missing_snapshot_symbols
            and not self.unmatched_snapshot_symbols
            and not self.duplicate_snapshot_symbols
        )

    @property
    def open_interest_coverage_count(self) -> int:
        return sum(
            quote.open_interest is not None and quote.open_interest_date is not None
            for quote in self.quotes
        )

    @property
    def open_interest_complete(self) -> bool:
        return bool(self.quotes) and self.open_interest_coverage_count == len(self.quotes)

    @property
    def is_consolidated_nbbo(self) -> bool:
        """True only when every returned quote is from consolidated NBBO."""
        return bool(self.quotes) and all(
            quote.is_consolidated_nbbo for quote in self.quotes
        )

    @property
    def execution_eligible(self) -> bool:
        """Require quote quality and consolidated NBBO provenance."""

        return (
            self.quality_passed
            and all(
                quote.execution_eligible and quote.is_consolidated_nbbo
                for quote in self.quotes
            )
        )


def _parse_timestamp(value: str | None) -> tuple[datetime | None, str | None]:
    if not isinstance(value, str) or not value.strip():
        return None, "missing_quote_timestamp"
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None, "invalid_quote_timestamp"
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None, "quote_timestamp_not_timezone_aware"
    return parsed.astimezone(timezone.utc), None


def _quality_issues(
    *,
    bid: Decimal | None,
    ask: Decimal | None,
    timestamp: datetime | None,
    timestamp_issue: str | None,
    now: datetime,
    bid_size: int | None,
    ask_size: int | None,
    policy: MarketDataQualityPolicy,
) -> tuple[str, ...]:
    issues: list[str] = []
    if bid is None or ask is None:
        issues.append("missing_bid_or_ask")
    else:
        if bid <= 0 or ask <= 0:
            issues.append("non_positive_bid_or_ask")
        elif ask < bid:
            issues.append("crossed_market")
        else:
            midpoint = (bid + ask) / Decimal("2")
            spread_fraction = (ask - bid) / midpoint
            if spread_fraction > policy.max_spread_fraction:
                issues.append("bid_ask_spread_exceeds_quality_limit")

    if bid_size is None or bid_size < policy.min_displayed_size:
        issues.append("bid_size_below_quality_minimum")
    if ask_size is None or ask_size < policy.min_displayed_size:
        issues.append("ask_size_below_quality_minimum")

    if timestamp_issue:
        issues.append(timestamp_issue)
    elif timestamp is not None:
        age_seconds = (now - timestamp).total_seconds()
        if age_seconds < -policy.max_future_skew_seconds:
            issues.append("quote_timestamp_too_far_in_future")
        elif age_seconds > policy.max_quote_age_seconds:
            issues.append("quote_is_stale")

    return tuple(issues)


def normalize_alpaca_snapshot(
    snapshot: AlpacaOptionChainSnapshot,
    *,
    policy: MarketDataQualityPolicy | None = None,
    now: datetime | None = None,
) -> NormalizedMarketDataBatch:
    """Convert an Alpaca response into timestamped, provenance-labelled quotes.

    Missing and unmatched snapshots are reported at batch level. A clean
    indicative quote can pass research-data quality checks, but it will still
    have execution_eligible=False because the Alpaca feed is not consolidated
    OPRA NBBO.
    """
    quality_policy = policy or MarketDataQualityPolicy()
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None or current.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    current = current.astimezone(timezone.utc)

    contracts_by_symbol = {contract.symbol: contract for contract in snapshot.contracts}
    quotes_by_symbol = {}
    unmatched: list[str] = []
    duplicates: list[str] = []

    for quote in snapshot.quotes:
        symbol = quote.contract_symbol
        if symbol not in contracts_by_symbol:
            unmatched.append(symbol)
            continue
        if symbol in quotes_by_symbol:
            duplicates.append(symbol)
            continue
        quotes_by_symbol[symbol] = quote

    normalized: list[NormalizedOptionQuote] = []
    for contract in snapshot.contracts:
        quote = quotes_by_symbol.get(contract.symbol)
        if quote is None:
            continue

        quote_timestamp, timestamp_issue = _parse_timestamp(quote.quote_timestamp)
        issues = _quality_issues(
            bid=quote.bid,
            ask=quote.ask,
            timestamp=quote_timestamp,
            timestamp_issue=timestamp_issue,
            now=current,
            bid_size=quote.bid_size,
            ask_size=quote.ask_size,
            policy=quality_policy,
        )
        quality_passed = not issues
        is_nbbo = snapshot.is_consolidated_nbbo
        execution_eligible = (
            quality_passed and is_nbbo and snapshot.execution_eligible
        )

        normalized.append(
            NormalizedOptionQuote(
                provider="alpaca",
                feed=snapshot.feed,
                underlying=snapshot.underlying,
                symbol=contract.symbol,
                option_type=contract.option_type,
                expiration_date=contract.expiration_date,
                strike=contract.strike_price,
                bid=quote.bid,
                ask=quote.ask,
                bid_size=quote.bid_size,
                ask_size=quote.ask_size,
                quote_timestamp=quote_timestamp,
                observed_at=snapshot.observed_at.astimezone(timezone.utc),
                request_id=snapshot.request_id,
                is_consolidated_nbbo=is_nbbo,
                quote_quality_passed=quality_passed,
                execution_eligible=execution_eligible,
                quality_issues=issues,
                open_interest=contract.open_interest,
                open_interest_date=contract.open_interest_date,
            )
        )

    present_symbols = set(quotes_by_symbol)
    missing = tuple(
        contract.symbol
        for contract in snapshot.contracts
        if contract.symbol not in present_symbols
    )

    return NormalizedMarketDataBatch(
        provider="alpaca",
        feed=snapshot.feed,
        underlying=snapshot.underlying,
        observed_at=snapshot.observed_at.astimezone(timezone.utc),
        underlying_reference_feed=(
            "iex" if snapshot.underlying_midpoint is not None else None
        ),
        underlying_midpoint=snapshot.underlying_midpoint,
        underlying_quote_timestamp=snapshot.underlying_quote_timestamp,
        request_id=snapshot.request_id,
        quotes=tuple(normalized),
        missing_snapshot_symbols=missing,
        unmatched_snapshot_symbols=tuple(unmatched),
        duplicate_snapshot_symbols=tuple(duplicates),
    )
