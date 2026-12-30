"""Authenticated, read-only client for the existing Massive MCP service.

The adapter intentionally exposes only Massive's three read-only tools. It does
not accept arbitrary tool names and contains no broker/order functionality.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Mapping
from urllib.parse import urlparse


ALLOWED_TOOLS = frozenset({"search_endpoints", "call_api", "query_data"})
REQUIRED_TOOLS = ALLOWED_TOOLS
DEFAULT_MASSIVE_MCP_URL = "https://mcp-massive-g0b4.onrender.com/mcp"


class MassiveMCPConfigurationError(ValueError):
    """Raised when authenticated Massive MCP configuration is incomplete."""


class MassiveMCPError(RuntimeError):
    """Raised when the read-only Massive MCP service fails or returns an error."""


@dataclass(frozen=True, slots=True)
class MassiveMCPSettings:
    url: str
    bearer_token: str

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "MassiveMCPSettings":
        source = env if env is not None else os.environ
        url = source.get("MASSIVE_MCP_URL", DEFAULT_MASSIVE_MCP_URL).strip()
        token = source.get("MASSIVE_MCP_AUTH_TOKEN", "").strip()
        parsed = urlparse(url)
        if parsed.scheme != "https" and parsed.hostname not in {"localhost", "127.0.0.1"}:
            raise MassiveMCPConfigurationError(
                "MASSIVE_MCP_URL must use HTTPS outside local development"
            )
        if not parsed.netloc or not parsed.path.endswith("/mcp"):
            raise MassiveMCPConfigurationError(
                "MASSIVE_MCP_URL must be a complete MCP endpoint ending in /mcp"
            )
        if not token:
            raise MassiveMCPConfigurationError(
                "MASSIVE_MCP_AUTH_TOKEN is required; configure it as a secret, never in source"
            )
        return cls(url=url, bearer_token=token)


class MassiveMCPAdapter:
    """Minimal client for the user's current Massive Streamable HTTP MCP server."""

    def __init__(self, settings: MassiveMCPSettings | None = None) -> None:
        self.settings = settings or MassiveMCPSettings.from_env()

    async def _invoke(self, tool_name: str, arguments: dict[str, Any] | None = None) -> str:
        if tool_name not in ALLOWED_TOOLS:
            raise MassiveMCPError(f"Tool is not permitted by the read-only adapter: {tool_name}")

        try:
            import httpx
            from mcp import ClientSession
            from mcp.client.streamable_http import streamable_http_client
        except ImportError as exc:
            raise MassiveMCPError(
                "MCP client dependencies are missing; install the project dependencies"
            ) from exc

        timeout = httpx.Timeout(30.0, read=300.0)
        headers = {"Authorization": f"Bearer {self.settings.bearer_token}"}
        try:
            async with httpx.AsyncClient(headers=headers, timeout=timeout) as http_client:
                async with streamable_http_client(
                    self.settings.url,
                    http_client=http_client,
                ) as (read_stream, write_stream, _get_session_id):
                    async with ClientSession(read_stream, write_stream) as session:
                        await session.initialize()
                        available = await session.list_tools()
                        names = {tool.name for tool in available.tools}
                        missing = REQUIRED_TOOLS - names
                        if missing:
                            raise MassiveMCPError(
                                f"Massive MCP is missing expected read-only tools: {sorted(missing)}"
                            )
                        result = await session.call_tool(
                            tool_name,
                            arguments=arguments or {},
                        )
        except MassiveMCPError:
            raise
        except Exception as exc:
            raise MassiveMCPError(
                f"Massive MCP request failed ({type(exc).__name__}); check service and credentials"
            ) from exc

        text_parts = [item.text for item in result.content if hasattr(item, "text")]
        output = "\n".join(text_parts).strip()
        if result.isError:
            raise MassiveMCPError(output or "Massive MCP returned a tool error")
        return output

    async def list_available_tools(self) -> tuple[str, ...]:
        """Connect and verify the expected read-only tool surface."""
        try:
            import httpx
            from mcp import ClientSession
            from mcp.client.streamable_http import streamable_http_client
        except ImportError as exc:
            raise MassiveMCPError("MCP client dependencies are missing") from exc

        timeout = httpx.Timeout(30.0, read=300.0)
        headers = {"Authorization": f"Bearer {self.settings.bearer_token}"}
        try:
            async with httpx.AsyncClient(headers=headers, timeout=timeout) as http_client:
                async with streamable_http_client(
                    self.settings.url,
                    http_client=http_client,
                ) as (read_stream, write_stream, _get_session_id):
                    async with ClientSession(read_stream, write_stream) as session:
                        await session.initialize()
                        tools = await session.list_tools()
                        return tuple(sorted(tool.name for tool in tools.tools))
        except Exception as exc:
            raise MassiveMCPError(
                f"Unable to list Massive MCP tools ({type(exc).__name__}); check service and credentials"
            ) from exc

    async def search_endpoints(self, query: str, *, market: str = "Options") -> str:
        if not query.strip():
            raise ValueError("query is required")
        return await self._invoke(
            "search_endpoints",
            {"query": query, "market": market, "detail": "more"},
        )

    async def call_api(
        self,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        store_as: str | None = None,
    ) -> str:
        if not path.startswith("/") or "?" in path or "#" in path:
            raise ValueError("path must be an absolute API path without query or fragment")
        if ".." in path or "\\" in path:
            raise ValueError("path traversal is not allowed")
        args: dict[str, Any] = {"path": path}
        if params is not None:
            args["params"] = params
        if store_as is not None:
            args["store_as"] = store_as
        return await self._invoke("call_api", args)

    async def query_data(self, sql: str) -> str:
        if not sql.strip():
            raise ValueError("sql is required")
        return await self._invoke("query_data", {"sql": sql})
