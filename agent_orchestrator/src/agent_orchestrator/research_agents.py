"""Safe interface boundary for future specialized research agents.

Agents return typed evidence only. This module intentionally has no proposal,
risk, broker, or execution methods.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol, runtime_checkable

from .research import ResearchEvidence


@dataclass(frozen=True, slots=True)
class ResearchRequest:
    """Bounded context supplied to a research agent for one collection pass."""

    request_id: str
    underlying: str
    as_of: datetime
    instrument: str | None = None
    categories: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.request_id.strip() or not self.underlying.strip():
            raise ValueError("request_id and underlying are required")
        if self.as_of.tzinfo is None or self.as_of.utcoffset() is None:
            raise ValueError("as_of must be timezone-aware")
        if self.instrument is not None and not self.instrument.strip():
            raise ValueError("instrument cannot be blank")
        if any(not category.strip() for category in self.categories):
            raise ValueError("categories cannot contain blanks")


@runtime_checkable
class ResearchAgent(Protocol):
    """A research-only producer; it cannot authorize or execute trades."""

    @property
    def agent_id(self) -> str: ...

    @property
    def agent_version(self) -> str: ...

    def collect(self, request: ResearchRequest) -> tuple[ResearchEvidence, ...]: ...


def validate_evidence_batch(
    request: ResearchRequest,
    evidence: tuple[ResearchEvidence, ...],
    *,
    agent_id: str,
    agent_version: str,
) -> tuple[ResearchEvidence, ...]:
    """Validate that an agent's output stays inside the requested research scope."""
    if not agent_id.strip() or not agent_version.strip():
        raise ValueError("agent_id and agent_version are required")
    if not evidence:
        raise ValueError("research agent must return at least one evidence record")
    ids = [item.evidence_id for item in evidence]
    if len(set(ids)) != len(ids):
        raise ValueError("research agent returned duplicate evidence IDs")
    for item in evidence:
        if item.underlying != request.underlying:
            raise ValueError("evidence underlying does not match research request")
        if request.instrument is not None and item.instrument != request.instrument:
            raise ValueError("evidence instrument does not match research request")
        if request.categories and item.category not in request.categories:
            raise ValueError("evidence category is outside research request")
        if item.agent_id != agent_id or item.agent_version != agent_version:
            raise ValueError("evidence agent identity does not match producer")
    return evidence
