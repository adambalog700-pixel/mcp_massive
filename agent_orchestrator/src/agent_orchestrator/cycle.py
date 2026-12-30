"""One decision cycle: validate, risk-check, and durably journal a proposal."""

from __future__ import annotations

from dataclasses import dataclass

from .models import PortfolioSnapshot, RiskDecision, RiskPolicy, StrategyProposal
from .risk import evaluate_proposal
from .storage import OrderIntentRecord, OrderIntentRepository


@dataclass(frozen=True, slots=True)
class CycleResult:
    decision: RiskDecision
    intent: OrderIntentRecord


def evaluate_and_record(
    proposal: StrategyProposal,
    portfolio: PortfolioSnapshot,
    policy: RiskPolicy,
    repository: OrderIntentRepository,
) -> CycleResult:
    decision = evaluate_proposal(proposal, portfolio, policy)
    intent = repository.record_decision(proposal, portfolio, decision)
    return CycleResult(decision=decision, intent=intent)
