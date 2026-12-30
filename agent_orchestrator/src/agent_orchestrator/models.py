"""Strict domain models shared by research, strategy, risk, and execution layers."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from decimal import Decimal
from enum import Enum
from typing import Any


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def require_aware(value: datetime, field_name: str) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} must be timezone-aware")


class ContractType(str, Enum):
    CALL = "call"
    PUT = "put"


class ProposalAction(str, Enum):
    BUY_TO_OPEN = "buy_to_open"


@dataclass(frozen=True, slots=True)
class OptionContract:
    symbol: str
    underlying: str
    contract_type: ContractType
    expiration: date
    strike: Decimal
    bid: Decimal
    ask: Decimal
    quote_timestamp: datetime
    open_interest: int | None
    open_interest_date: date | None
    provider: str
    feed: str
    quote_quality_passed: bool
    is_consolidated_nbbo: bool
    contract_multiplier: int = 100

    def __post_init__(self) -> None:
        if not self.symbol.strip() or not self.underlying.strip():
            raise ValueError("Contract symbol and underlying are required")
        if self.strike <= 0:
            raise ValueError("Strike must be positive")
        if self.bid < 0 or self.ask <= 0 or self.ask < self.bid:
            raise ValueError("Quote must have non-negative bid and ask >= bid > 0")
        if self.open_interest is not None and self.open_interest < 0:
            raise ValueError("Open interest cannot be negative")
        if not self.provider.strip() or not self.feed.strip():
            raise ValueError("Quote provider and feed are required")
        if self.contract_multiplier < 1:
            raise ValueError("contract_multiplier must be at least one")
        require_aware(self.quote_timestamp, "quote_timestamp")

    @property
    def midpoint(self) -> Decimal:
        return (self.bid + self.ask) / Decimal("2")

    @property
    def spread_fraction(self) -> Decimal:
        mid = self.midpoint
        if mid <= 0:
            return Decimal("Infinity")
        return (self.ask - self.bid) / mid

    def days_to_expiration(self, as_of: date) -> int:
        return (self.expiration - as_of).days


@dataclass(frozen=True, slots=True)
class StrategyProposal:
    proposal_id: str
    idempotency_key: str
    account_id: str
    contract: OptionContract
    action: ProposalAction
    quantity: int
    limit_price: Decimal
    max_loss: Decimal
    thesis: str
    created_at: datetime = field(default_factory=utc_now)

    def __post_init__(self) -> None:
        if not self.proposal_id.strip() or not self.idempotency_key.strip():
            raise ValueError("proposal_id and idempotency_key are required")
        if not self.account_id.strip():
            raise ValueError("account_id is required")
        if self.quantity < 1:
            raise ValueError("quantity must be at least one")
        if self.limit_price <= 0 or self.max_loss <= 0:
            raise ValueError("limit_price and max_loss must be positive")
        if not self.thesis.strip():
            raise ValueError("A documented thesis is required")
        require_aware(self.created_at, "created_at")


@dataclass(frozen=True, slots=True)
class PortfolioSnapshot:
    account_id: str
    net_liquidation: Decimal
    options_buying_power: Decimal
    open_option_max_loss: Decimal
    daily_realized_pnl: Decimal
    opening_trades_today: int
    open_option_positions: int
    observed_at: datetime = field(default_factory=utc_now)

    def __post_init__(self) -> None:
        if not self.account_id.strip():
            raise ValueError("account_id is required")
        for name in ("net_liquidation", "options_buying_power", "open_option_max_loss"):
            if getattr(self, name) < 0:
                raise ValueError(f"{name} cannot be negative")
        if self.opening_trades_today < 0 or self.open_option_positions < 0:
            raise ValueError("Portfolio counts cannot be negative")
        require_aware(self.observed_at, "observed_at")


@dataclass(frozen=True, slots=True)
class RiskPolicy:
    """Explicit risk limits. There are deliberately no permissive defaults."""

    max_new_openings_per_day: int
    max_trade_risk_fraction: Decimal
    max_total_open_risk_fraction: Decimal
    max_daily_loss_fraction: Decimal
    min_days_to_expiration: int
    min_open_interest: int
    max_open_interest_age_days: int
    require_consolidated_nbbo: bool
    max_spread_fraction: Decimal
    max_quote_age_seconds: int
    max_portfolio_snapshot_age_seconds: int

    def __post_init__(self) -> None:
        if self.max_new_openings_per_day < 1:
            raise ValueError("max_new_openings_per_day must be >= 1")
        if not isinstance(self.require_consolidated_nbbo, bool):
            raise ValueError("require_consolidated_nbbo must be a boolean")
        for name in (
            "max_trade_risk_fraction",
            "max_total_open_risk_fraction",
            "max_daily_loss_fraction",
            "max_spread_fraction",
        ):
            value = getattr(self, name)
            if value <= 0 or value > 1:
                raise ValueError(f"{name} must be in (0, 1]")
        for name in (
            "min_days_to_expiration",
            "min_open_interest",
            "max_open_interest_age_days",
            "max_quote_age_seconds",
            "max_portfolio_snapshot_age_seconds",
        ):
            if getattr(self, name) < 0:
                raise ValueError(f"{name} cannot be negative")


@dataclass(frozen=True, slots=True)
class RiskDecision:
    allowed: bool
    reasons: tuple[str, ...]
    evaluated_at: datetime = field(default_factory=utc_now)

    def __post_init__(self) -> None:
        require_aware(self.evaluated_at, "evaluated_at")
        if self.allowed and self.reasons:
            raise ValueError("An allowed decision cannot contain blocking reasons")
        if not self.allowed and not self.reasons:
            raise ValueError("A denied decision must explain why")

    def as_dict(self) -> dict[str, Any]:
        return {
            "allowed": self.allowed,
            "reasons": list(self.reasons),
            "evaluated_at": self.evaluated_at.isoformat(),
        }
