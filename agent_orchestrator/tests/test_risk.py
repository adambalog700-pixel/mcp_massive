from dataclasses import replace
from datetime import timedelta
from decimal import Decimal

from agent_orchestrator.risk import evaluate_proposal


def test_eligible_proposal_passes_gate(proposal, portfolio, policy):
    decision = evaluate_proposal(proposal, portfolio, policy)
    assert decision.allowed is True
    assert decision.reasons == ()


def test_account_mismatch_fails_closed(proposal, portfolio, policy):
    changed = replace(proposal, account_id="different-account")
    decision = evaluate_proposal(changed, portfolio, policy)
    assert not decision.allowed
    assert "proposal account does not match portfolio snapshot" in decision.reasons


def test_stale_quote_is_blocked(proposal, portfolio, policy):
    stale_contract = replace(
        proposal.contract,
        quote_timestamp=proposal.contract.quote_timestamp - timedelta(seconds=90),
    )
    decision = evaluate_proposal(replace(proposal, contract=stale_contract), portfolio, policy)
    assert "option quote is stale" in decision.reasons


def test_daily_limit_blocks_another_opening(proposal, portfolio, policy):
    changed = replace(portfolio, opening_trades_today=1)
    decision = evaluate_proposal(proposal, changed, policy)
    assert "daily opening-trade limit reached" in decision.reasons


def test_over_budget_premium_is_blocked(proposal, portfolio, policy):
    changed = replace(proposal, max_loss=Decimal("1500"))
    decision = evaluate_proposal(changed, portfolio, policy)
    assert "single-trade max loss exceeds policy fraction of net liquidation" in decision.reasons


def test_daily_loss_limit_blocks(proposal, portfolio, policy):
    changed = replace(portfolio, daily_realized_pnl=Decimal("-300"))
    decision = evaluate_proposal(proposal, changed, policy)
    assert "daily realized loss limit reached" in decision.reasons


def test_stale_portfolio_is_blocked(proposal, portfolio, policy):
    changed = replace(portfolio, observed_at=portfolio.observed_at - timedelta(minutes=5))
    decision = evaluate_proposal(proposal, changed, policy)
    assert "portfolio snapshot is stale" in decision.reasons
