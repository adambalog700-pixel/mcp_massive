from dataclasses import replace
from decimal import Decimal

import pytest

from agent_orchestrator.risk import evaluate_proposal
from agent_orchestrator.storage import IdempotencyConflict, OrderIntentRepository


def test_persists_review_intent_and_returns_same_record_on_retry(
    tmp_path, proposal, portfolio, policy
):
    repository = OrderIntentRepository(tmp_path / "journal.sqlite3")
    decision = evaluate_proposal(proposal, portfolio, policy)
    first = repository.record_decision(proposal, portfolio, decision)
    second = repository.record_decision(proposal, portfolio, decision)
    assert first.status == "READY_FOR_PAPER_REVIEW"
    assert second == first
    assert repository.get(proposal.idempotency_key) == first


def test_blocked_intent_is_stored(tmp_path, proposal, portfolio, policy):
    repository = OrderIntentRepository(tmp_path / "journal.sqlite3")
    blocked_portfolio = replace(portfolio, opening_trades_today=1)
    decision = evaluate_proposal(proposal, blocked_portfolio, policy)
    record = repository.record_decision(proposal, blocked_portfolio, decision)
    assert record.status == "BLOCKED"
    assert record.risk_decision["allowed"] is False


def test_idempotency_key_cannot_be_reused_for_different_order(
    tmp_path, proposal, portfolio, policy
):
    repository = OrderIntentRepository(tmp_path / "journal.sqlite3")
    decision = evaluate_proposal(proposal, portfolio, policy)
    repository.record_decision(proposal, portfolio, decision)
    conflicting = replace(proposal, quantity=2, max_loss=Decimal("1000"))
    with pytest.raises(IdempotencyConflict):
        repository.record_decision(conflicting, portfolio, decision)
