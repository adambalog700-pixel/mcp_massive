"""Runtime settings. Live execution is explicitly unavailable in this version."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping


@dataclass(frozen=True, slots=True)
class Settings:
    execution_mode: str
    database_path: Path
    trading_enabled: bool

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "Settings":
        source = env if env is not None else os.environ
        mode = source.get("EXECUTION_MODE", "disabled").strip().lower()
        if mode not in {"disabled", "paper"}:
            raise ValueError(
                "EXECUTION_MODE must be 'disabled' or 'paper'; live execution "
                "is not implemented in this build"
            )
        enabled_raw = source.get("TRADING_ENABLED", "false").strip().lower()
        if enabled_raw not in {"true", "false", "1", "0", "yes", "no"}:
            raise ValueError("TRADING_ENABLED must be a boolean string")
        enabled = enabled_raw in {"true", "1", "yes"}
        if mode == "disabled" and enabled:
            raise ValueError("TRADING_ENABLED cannot be true when execution is disabled")
        return cls(
            execution_mode=mode,
            database_path=Path(source.get("DATABASE_PATH", "./data/options_agent.sqlite3")),
            trading_enabled=enabled,
        )
