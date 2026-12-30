from datetime import date, datetime, timezone
from decimal import Decimal

import pytest

from agent_orchestrator.models import (
    ContractType, OptionContract, PortfolioSnapshot, ProposalAction, RiskPolicy, StrategyProposal
)


@pytest.fixture
def policy():
    return RiskPolicy(
        max_new_openings_per_day=1,
        max_trade_risk_fraction=Decimal("0.10"),
        max_total_open_risk_fraction=Decimal("0.20"),
        max_daily_loss_fraction=Decimal("0.03"),
        min_days_to_expiration=10,
        min_open_interest=500,
        max_open_interest_age_days=5,
        require_consolidated_nbbo=True,
        max_spread_fraction=Decimal("0.15"),
        max_quote_age_seconds=30,
        max_portfolio_snapshot_age_seconds=60,
    )


@pytest.fixture
def proposal():
    now = datetime.now(timezone.utc)
    contract = OptionContract(
        symbol="SPY270115C00740000",
        underlying="SPY",
        contract_type=ContractType.CALL,
        expiration=date.fromordinal(now.date().toordinal() + 30),
        strike=Decimal("740"),
        bid=Decimal("4.90"),
        ask=Decimal("5.00"),
        quote_timestamp=now,
        open_interest=1500,
        open_interest_date=now.date(),
        provider="test-provider",
        feed="consolidated-opra",
        quote_quality_passed=True,
        is_consolidated_nbbo=True,
    )
    return StrategyProposal(
        proposal_id="proposal-001",
        idempotency_key="account-a:proposal-001",
        account_id="account-a",
        contract=contract,
        action=ProposalAction.BUY_TO_OPEN,
        quantity=1,
        limit_price=Decimal("5.00"),
        max_loss=Decimal("500"),
        thesis="Illustrative test proposal; not a market recommendation.",
        created_at=now,
    )


@pytest.fixture
def portfolio():
    return PortfolioSnapshot(
        account_id="account-a",
        net_liquidation=Decimal("10000"),
        options_buying_power=Decimal("2000"),
        open_option_max_loss=Decimal("500"),
        daily_realized_pnl=Decimal("0"),
        opening_trades_today=0,
        open_option_positions=1,
    )
