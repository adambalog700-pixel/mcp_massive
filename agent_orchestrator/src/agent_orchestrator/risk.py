"""Deterministic, fail-closed risk evaluation. This module never submits orders."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from .models import PortfolioSnapshot, RiskDecision, RiskPolicy, StrategyProposal


def evaluate_proposal(
    proposal: StrategyProposal,
    portfolio: PortfolioSnapshot,
    policy: RiskPolicy,
    *,
    now: datetime | None = None,
) -> RiskDecision:
    """Evaluate a long-option opening proposal against explicit limits.

    Passing this gate means only eligible for a separate review/paper workflow;
    it does not authorize broker submission.
    """
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None or current.utcoffset() is None:
        raise ValueError("now must be timezone-aware")

    reasons: list[str] = []
    contract = proposal.contract

    if proposal.account_id != portfolio.account_id:
        reasons.append("proposal account does not match portfolio snapshot")
    if portfolio.net_liquidation <= 0:
        reasons.append("portfolio net liquidation must be positive")

    quote_age = (current - contract.quote_timestamp).total_seconds()
    if quote_age < -5:
        reasons.append("option quote timestamp is in the future")
    elif quote_age > policy.max_quote_age_seconds:
        reasons.append("option quote is stale")

    portfolio_age = (current - portfolio.observed_at).total_seconds()
    if portfolio_age < -5:
        reasons.append("portfolio snapshot timestamp is in the future")
    elif portfolio_age > policy.max_portfolio_snapshot_age_seconds:
        reasons.append("portfolio snapshot is stale")

    dte = contract.days_to_expiration(current.date())
    if dte < policy.min_days_to_expiration:
        reasons.append("days to expiration is below policy minimum")
    if not contract.quote_quality_passed:
        reasons.append("option quote failed market-data quality checks")
    if policy.require_consolidated_nbbo and not contract.is_consolidated_nbbo:
        reasons.append("option quote is not consolidated OPRA NBBO")

    if contract.open_interest is None:
        reasons.append("open interest is missing")
    elif contract.open_interest < policy.min_open_interest:
        reasons.append("open interest is below policy minimum")

    if contract.open_interest_date is None:
        reasons.append("open-interest reference date is missing")
    else:
        open_interest_age_days = (current.date() - contract.open_interest_date).days
        if open_interest_age_days < 0:
            reasons.append("open-interest reference date is in the future")
        elif open_interest_age_days > policy.max_open_interest_age_days:
            reasons.append("open-interest data is stale")

    if contract.spread_fraction > policy.max_spread_fraction:
        reasons.append("bid/ask spread exceeds policy maximum")

    if proposal.quantity < 1 or proposal.limit_price <= 0:
        reasons.append("invalid quantity or limit price")
    minimum_premium_risk = (
        proposal.limit_price * Decimal(contract.contract_multiplier) * proposal.quantity
    )
    if proposal.max_loss < minimum_premium_risk:
        reasons.append("declared max loss is below long-option premium at limit price")
    if proposal.max_loss > portfolio.options_buying_power:
        reasons.append("proposed max loss exceeds options buying power")

    if portfolio.opening_trades_today >= policy.max_new_openings_per_day:
        reasons.append("daily opening-trade limit reached")

    if portfolio.net_liquidation > 0:
        if proposal.max_loss > portfolio.net_liquidation * policy.max_trade_risk_fraction:
            reasons.append("single-trade max loss exceeds policy fraction of net liquidation")
        total_open_risk = portfolio.open_option_max_loss + proposal.max_loss
        if total_open_risk > portfolio.net_liquidation * policy.max_total_open_risk_fraction:
            reasons.append("aggregate open-option risk would exceed policy limit")
        daily_loss_limit = portfolio.net_liquidation * policy.max_daily_loss_fraction
        if portfolio.daily_realized_pnl <= -daily_loss_limit:
            reasons.append("daily realized loss limit reached")

    return RiskDecision(allowed=not reasons, reasons=tuple(reasons), evaluated_at=current)
