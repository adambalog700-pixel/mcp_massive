"""Typed, provenance-preserving research evidence records.

Research evidence can inform strategy analysis but cannot authorize execution.
The evidence type deliberately distinguishes facts, observations, interpretations,
and projections so downstream agents cannot silently treat a hypothesis as a fact.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from enum import Enum
from typing import Any, Mapping


class EvidenceType(str, Enum):
    HISTORICAL_FACT = "historical_fact"
    MARKET_OBSERVATION = "market_observation"
    AGENT_INTERPRETATION = "agent_interpretation"
    HYPOTHETICAL_PROJECTION = "hypothetical_projection"


def _require_aware(value: datetime, name: str) -> None:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{name} must be timezone-aware")


def _utc_iso(value: datetime) -> str:
    _require_aware(value, "timestamp")
    return value.astimezone(timezone.utc).isoformat()


def _validate_ids(values: tuple[str, ...], field_name: str) -> None:
    if any(not value.strip() for value in values):
        raise ValueError(f"{field_name} cannot contain blank identifiers")
    if len(set(values)) != len(values):
        raise ValueError(f"{field_name} cannot contain duplicates")


@dataclass(frozen=True, slots=True)
class ResearchEvidence:
    """One immutable, auditable research observation or claim."""

    evidence_id: str
    evidence_type: EvidenceType
    provider: str
    source_id: str
    source_reference: str
    retrieved_at: datetime
    observed_at: datetime | None
    underlying: str
    instrument: str
    category: str
    tags: tuple[str, ...]
    finding: str
    confidence: Decimal
    uncertainty: str
    supporting_evidence_ids: tuple[str, ...]
    contradictory_evidence_ids: tuple[str, ...]
    freshness_ttl_seconds: int | None
    agent_id: str
    agent_version: str
    related_proposal_ids: tuple[str, ...] = ()
    related_decision_ids: tuple[str, ...] = ()
    related_trade_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for field_name in (
            "evidence_id", "provider", "source_id", "source_reference",
            "underlying", "instrument", "category", "finding", "uncertainty",
            "agent_id", "agent_version",
        ):
            if not getattr(self, field_name).strip():
                raise ValueError(f"{field_name} is required")
        _require_aware(self.retrieved_at, "retrieved_at")
        if self.observed_at is not None:
            _require_aware(self.observed_at, "observed_at")
        if not self.tags or any(not tag.strip() for tag in self.tags):
            raise ValueError("at least one non-blank tag is required")
        if len(set(self.tags)) != len(self.tags):
            raise ValueError("tags cannot contain duplicates")
        try:
            confidence = Decimal(str(self.confidence))
        except (InvalidOperation, ValueError) as exc:
            raise ValueError("confidence must be a decimal between 0 and 1") from exc
        if not confidence.is_finite() or not Decimal("0") <= confidence <= Decimal("1"):
            raise ValueError("confidence must be between 0 and 1")
        if self.freshness_ttl_seconds is not None:
            if not isinstance(self.freshness_ttl_seconds, int) or isinstance(self.freshness_ttl_seconds, bool):
                raise ValueError("freshness_ttl_seconds must be an integer or None")
            if self.freshness_ttl_seconds < 0:
                raise ValueError("freshness_ttl_seconds cannot be negative")
        _validate_ids(self.supporting_evidence_ids, "supporting_evidence_ids")
        _validate_ids(self.contradictory_evidence_ids, "contradictory_evidence_ids")
        _validate_ids(self.related_proposal_ids, "related_proposal_ids")
        _validate_ids(self.related_decision_ids, "related_decision_ids")
        _validate_ids(self.related_trade_ids, "related_trade_ids")
        if self.evidence_id in self.supporting_evidence_ids or self.evidence_id in self.contradictory_evidence_ids:
            raise ValueError("evidence cannot support or contradict itself")

    @property
    def expires_at(self) -> datetime | None:
        if self.freshness_ttl_seconds is None:
            return None
        return self.retrieved_at + timedelta(seconds=self.freshness_ttl_seconds)

    def is_fresh(self, *, as_of: datetime) -> bool:
        _require_aware(as_of, "as_of")
        expires_at = self.expires_at
        return expires_at is None or as_of.astimezone(timezone.utc) <= expires_at.astimezone(timezone.utc)

    def as_dict(self) -> dict[str, Any]:
        return {
            "evidence_id": self.evidence_id,
            "evidence_type": self.evidence_type.value,
            "provider": self.provider,
            "source_id": self.source_id,
            "source_reference": self.source_reference,
            "retrieved_at": _utc_iso(self.retrieved_at),
            "observed_at": _utc_iso(self.observed_at) if self.observed_at else None,
            "underlying": self.underlying,
            "instrument": self.instrument,
            "category": self.category,
            "tags": list(self.tags),
            "finding": self.finding,
            "confidence": str(self.confidence),
            "uncertainty": self.uncertainty,
            "supporting_evidence_ids": list(self.supporting_evidence_ids),
            "contradictory_evidence_ids": list(self.contradictory_evidence_ids),
            "freshness_ttl_seconds": self.freshness_ttl_seconds,
            "agent_id": self.agent_id,
            "agent_version": self.agent_version,
            "related_proposal_ids": list(self.related_proposal_ids),
            "related_decision_ids": list(self.related_decision_ids),
            "related_trade_ids": list(self.related_trade_ids),
        }

    def content_hash(self) -> str:
        payload = self.as_dict()
        payload.pop("evidence_id")
        encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ResearchEvidence":
        def timestamp(value: Any, field_name: str) -> datetime | None:
            if value is None and field_name == "observed_at":
                return None
            if not isinstance(value, str):
                raise ValueError(f"{field_name} must be an ISO timestamp")
            try:
                return datetime.fromisoformat(value.replace("Z", "+00:00"))
            except ValueError as exc:
                raise ValueError(f"{field_name} must be an ISO timestamp") from exc

        try:
            return cls(
                evidence_id=str(payload["evidence_id"]),
                evidence_type=EvidenceType(payload["evidence_type"]),
                provider=str(payload["provider"]),
                source_id=str(payload["source_id"]),
                source_reference=str(payload["source_reference"]),
                retrieved_at=timestamp(payload["retrieved_at"], "retrieved_at"),
                observed_at=timestamp(payload.get("observed_at"), "observed_at"),
                underlying=str(payload["underlying"]),
                instrument=str(payload["instrument"]),
                category=str(payload["category"]),
                tags=tuple(str(item) for item in payload["tags"]),
                finding=str(payload["finding"]),
                confidence=Decimal(str(payload["confidence"])),
                uncertainty=str(payload["uncertainty"]),
                supporting_evidence_ids=tuple(str(item) for item in payload.get("supporting_evidence_ids", ())),
                contradictory_evidence_ids=tuple(str(item) for item in payload.get("contradictory_evidence_ids", ())),
                freshness_ttl_seconds=payload.get("freshness_ttl_seconds"),
                agent_id=str(payload["agent_id"]),
                agent_version=str(payload["agent_version"]),
                related_proposal_ids=tuple(str(item) for item in payload.get("related_proposal_ids", ())),
                related_decision_ids=tuple(str(item) for item in payload.get("related_decision_ids", ())),
                related_trade_ids=tuple(str(item) for item in payload.get("related_trade_ids", ())),
            )
        except (KeyError, TypeError, ValueError, InvalidOperation) as exc:
            if isinstance(exc, ValueError) and str(exc):
                raise
            raise ValueError("malformed research evidence payload") from exc
