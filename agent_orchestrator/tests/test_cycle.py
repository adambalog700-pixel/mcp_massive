from agent_orchestrator.cycle import evaluate_and_record
from agent_orchestrator.storage import OrderIntentRepository


def test_cycle_risk_checks_and_records_without_execution(tmp_path, proposal, portfolio, policy):
    repository = OrderIntentRepository(tmp_path / "journal.sqlite3")
    result = evaluate_and_record(proposal, portfolio, policy, repository)
    assert result.decision.allowed is True
    assert result.intent.status == "READY_FOR_PAPER_REVIEW"
