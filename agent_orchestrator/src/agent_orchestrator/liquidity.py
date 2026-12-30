"""Research-stage option liquidity screening.

This module evaluates quote quality and dated open-interest metadata. It does
not authorize orders and does not turn indicative quotes into executable data.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from .market_data import NormalizedMarketDataBatch, NormalizedOptionQuote


@dataclass(frozen=True, slots=True)
class LiquidityPolicy:
    """Explicit research-screen limits, separate from broker execution rules."""

    min_open_interest: int
    max_open_interest_age_days: int

    def __post_init__(self) -> None:
        if self.min_open_interest < 0:
            raise ValueError("min_open_interest cannot be negative")
        if self.max_open_interest_age_days < 0:
            raise ValueError("max_open_interest_age_days cannot be negative")


@dataclass(frozen=True, slots=True)
class ContractLiquidityDecision:
    symbol: str
    eligible: bool
    open_interest: int | None
    open_interest_date: date | None
    open_interest_age_days: int | None
    reasons: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class LiquidityScreenResult:
    evaluated_on: date
    policy: LiquidityPolicy
    decisions: tuple[ContractLiquidityDecision, ...]
    batch_complete: bool

    @property
    def eligible_count(self) -> int:
        return sum(decision.eligible for decision in self.decisions)

    @property
    def rejected_count(self) -> int:
        return len(self.decisions) - self.eligible_count

    @property
    def passed(self) -> bool:
        return (
            bool(self.decisions)
            and self.batch_complete
            and self.eligible_count == len(self.decisions)
        )


def evaluate_contract_liquidity(
    quote: NormalizedOptionQuote,
    policy: LiquidityPolicy,
    *,
    as_of: date,
) -> ContractLiquidityDecision:
    """Screen one normalized quote using quality, OI value, and OI date."""
    reasons: list[str] = []
    if not quote.quote_quality_passed:
        reasons.append("quote_quality_failed")

    oi = quote.open_interest
    oi_date = quote.open_interest_date
    oi_age: int | None = None

    if oi is None:
        reasons.append("open_interest_missing")
    elif oi < policy.min_open_interest:
        reasons.append("open_interest_below_minimum")

    if oi_date is None:
        reasons.append("open_interest_date_missing")
    else:
        oi_age = (as_of - oi_date).days
        if oi_age < 0:
            reasons.append("open_interest_date_in_future")
        elif oi_age > policy.max_open_interest_age_days:
            reasons.append("open_interest_stale")

    return ContractLiquidityDecision(
        symbol=quote.symbol,
        eligible=not reasons,
        open_interest=oi,
        open_interest_date=oi_date,
        open_interest_age_days=oi_age,
        reasons=tuple(reasons),
    )


def evaluate_liquidity(
    batch: NormalizedMarketDataBatch,
    policy: LiquidityPolicy,
    *,
    as_of: date,
) -> LiquidityScreenResult:
    """Evaluate all returned quotes; incomplete batches cannot pass overall."""
    decisions = tuple(
        evaluate_contract_liquidity(quote, policy, as_of=as_of)
        for quote in batch.quotes
    )
    batch_complete = not (
        batch.missing_snapshot_symbols
        or batch.unmatched_snapshot_symbols
        or batch.duplicate_snapshot_symbols
    )
    return LiquidityScreenResult(
        evaluated_on=as_of,
        policy=policy,
        decisions=decisions,
        batch_complete=batch_complete,
    )
