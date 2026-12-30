import pytest

from agent_orchestrator.massive import (
    MassiveMCPConfigurationError,
    MassiveMCPSettings,
)


def test_massive_mcp_settings_requires_token():
    with pytest.raises(MassiveMCPConfigurationError, match="AUTH_TOKEN is required"):
        MassiveMCPSettings.from_env({})


def test_massive_mcp_settings_default_url_and_secret_token():
    settings = MassiveMCPSettings.from_env({"MASSIVE_MCP_AUTH_TOKEN": "test-token"})
    assert settings.url == "https://mcp-massive-g0b4.onrender.com/mcp"
    assert settings.bearer_token == "test-token"


def test_massive_mcp_settings_requires_tls_outside_localhost():
    with pytest.raises(MassiveMCPConfigurationError, match="HTTPS"):
        MassiveMCPSettings.from_env(
            {"MASSIVE_MCP_URL": "http://example.com/mcp", "MASSIVE_MCP_AUTH_TOKEN": "x"}
        )


def test_massive_mcp_settings_requires_mcp_endpoint():
    with pytest.raises(MassiveMCPConfigurationError, match="ending in /mcp"):
        MassiveMCPSettings.from_env(
            {"MASSIVE_MCP_URL": "https://example.com", "MASSIVE_MCP_AUTH_TOKEN": "x"}
        )
