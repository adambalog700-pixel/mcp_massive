import pytest

from agent_orchestrator.settings import Settings


def test_defaults_to_execution_disabled():
    settings = Settings.from_env({})
    assert settings.execution_mode == "disabled"
    assert settings.trading_enabled is False


def test_paper_mode_can_be_selected_without_enabling_live_trading():
    settings = Settings.from_env({"EXECUTION_MODE": "paper", "TRADING_ENABLED": "false"})
    assert settings.execution_mode == "paper"
    assert settings.trading_enabled is False


def test_live_mode_is_rejected():
    with pytest.raises(ValueError, match="live execution is not implemented"):
        Settings.from_env({"EXECUTION_MODE": "live"})


def test_cannot_enable_trading_when_execution_is_disabled():
    with pytest.raises(ValueError, match="cannot be true"):
        Settings.from_env({"EXECUTION_MODE": "disabled", "TRADING_ENABLED": "true"})
