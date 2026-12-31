"""Durable SQLite journal for proposal decisions and idempotent order intents."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .models import PortfolioSnapshot, RiskDecision, StrategyProposal
from .research import ResearchEvidence


class IdempotencyConflict(RuntimeError):
    """Raised when an idempotency key is reused for different order details."""


class DuplicateEvidence(RuntimeError):
    """Raised when a distinct evidence ID repeats an existing evidence payload."""


class EvidenceConflict(RuntimeError):
    """Raised when an evidence ID is reused for different content."""


@dataclass(frozen=True, slots=True)
class OrderIntentRecord:
    idempotency_key: str
    proposal_id: str
    account_id: str
    option_symbol: str
    action: str
    quantity: int
    limit_price: str
    max_loss: str
    status: str
    risk_decision: dict[str, Any]
    created_at: str


class OrderIntentRepository:
    """Persist decisions locally; does not communicate with a broker."""

    def __init__(self, database_path: str | Path) -> None:
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA foreign_keys=ON")
        return connection

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS order_intents (
                    idempotency_key TEXT PRIMARY KEY,
                    proposal_id TEXT NOT NULL,
                    account_id TEXT NOT NULL,
                    option_symbol TEXT NOT NULL,
                    action TEXT NOT NULL,
                    quantity INTEGER NOT NULL CHECK(quantity > 0),
                    limit_price TEXT NOT NULL,
                    max_loss TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('BLOCKED', 'READY_FOR_PAPER_REVIEW')),
                    risk_decision_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_order_intents_account_created "
                "ON order_intents(account_id, created_at)"
            )

    def record_decision(
        self,
        proposal: StrategyProposal,
        portfolio: PortfolioSnapshot,
        decision: RiskDecision,
    ) -> OrderIntentRecord:
        status = "READY_FOR_PAPER_REVIEW" if decision.allowed else "BLOCKED"
        payload = {
            **decision.as_dict(),
            "portfolio_observed_at": portfolio.observed_at.isoformat(),
            "portfolio_net_liquidation": str(portfolio.net_liquidation),
        }
        now = datetime.now(timezone.utc).isoformat()
        values = (
            proposal.idempotency_key,
            proposal.proposal_id,
            proposal.account_id,
            proposal.contract.symbol,
            proposal.action.value,
            proposal.quantity,
            str(proposal.limit_price),
            str(proposal.max_loss),
            status,
            json.dumps(payload, sort_keys=True),
            now,
        )
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            existing = connection.execute(
                "SELECT * FROM order_intents WHERE idempotency_key = ?",
                (proposal.idempotency_key,),
            ).fetchone()
            if existing is not None:
                immutable_existing = (
                    existing["account_id"], existing["option_symbol"], existing["action"],
                    existing["quantity"], existing["limit_price"], existing["max_loss"],
                )
                immutable_new = (
                    proposal.account_id, proposal.contract.symbol, proposal.action.value,
                    proposal.quantity, str(proposal.limit_price), str(proposal.max_loss),
                )
                if immutable_existing != immutable_new:
                    raise IdempotencyConflict(
                        "idempotency_key already exists with different order details"
                    )
                return self._to_record(existing)
            connection.execute(
                """INSERT INTO order_intents (
                    idempotency_key, proposal_id, account_id, option_symbol, action,
                    quantity, limit_price, max_loss, status, risk_decision_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                values,
            )
            row = connection.execute(
                "SELECT * FROM order_intents WHERE idempotency_key = ?",
                (proposal.idempotency_key,),
            ).fetchone()
            assert row is not None
            return self._to_record(row)

    @staticmethod
    def _to_record(row: sqlite3.Row) -> OrderIntentRecord:
        return OrderIntentRecord(
            idempotency_key=row["idempotency_key"],
            proposal_id=row["proposal_id"],
            account_id=row["account_id"],
            option_symbol=row["option_symbol"],
            action=row["action"],
            quantity=row["quantity"],
            limit_price=row["limit_price"],
            max_loss=row["max_loss"],
            status=row["status"],
            risk_decision=json.loads(row["risk_decision_json"]),
            created_at=row["created_at"],
        )

    def get(self, idempotency_key: str) -> OrderIntentRecord | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM order_intents WHERE idempotency_key = ?",
                (idempotency_key,),
            ).fetchone()
        return self._to_record(row) if row is not None else None

    def _initialize_evidence(self, connection: sqlite3.Connection) -> None:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS research_evidence (
                evidence_id TEXT PRIMARY KEY,
                content_hash TEXT NOT NULL UNIQUE,
                payload_json TEXT NOT NULL,
                provider TEXT NOT NULL,
                source_id TEXT NOT NULL,
                underlying TEXT NOT NULL,
                category TEXT NOT NULL,
                observed_at TEXT,
                retrieved_at TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_research_evidence_lookup "
            "ON research_evidence(underlying, category, observed_at, retrieved_at)"
        )

    def append_evidence(self, evidence: ResearchEvidence) -> ResearchEvidence:
        """Append evidence once; retries return the exact existing record."""
        payload = evidence.as_dict()
        payload_json = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        content_hash = evidence.content_hash()
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as connection:
            self._initialize_evidence(connection)
            connection.execute("BEGIN IMMEDIATE")
            existing = connection.execute(
                "SELECT * FROM research_evidence WHERE evidence_id = ?", (evidence.evidence_id,)
            ).fetchone()
            if existing is not None:
                if existing["content_hash"] != content_hash:
                    raise EvidenceConflict("evidence_id already exists with different content")
                return ResearchEvidence.from_dict(json.loads(existing["payload_json"]))
            duplicate = connection.execute(
                "SELECT evidence_id FROM research_evidence WHERE content_hash = ?", (content_hash,)
            ).fetchone()
            if duplicate is not None:
                raise DuplicateEvidence(
                    f"evidence payload already exists as {duplicate['evidence_id']}"
                )
            connection.execute(
                "INSERT INTO research_evidence "
                "(evidence_id, content_hash, payload_json, provider, source_id, underlying, "
                "category, observed_at, retrieved_at, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    evidence.evidence_id, content_hash, payload_json, evidence.provider,
                    evidence.source_id, evidence.underlying, evidence.category,
                    _timestamp_text(evidence.observed_at), _timestamp_text(evidence.retrieved_at), now,
                ),
            )
        return evidence

    def search_evidence(
        self,
        *,
        underlying: str | None = None,
        category: str | None = None,
        tags: tuple[str, ...] = (),
        source_id: str | None = None,
        start_time: datetime | None = None,
        end_time: datetime | None = None,
        as_of: datetime | None = None,
        fresh_only: bool = False,
        limit: int = 100,
    ) -> list[ResearchEvidence]:
        """Deterministically retrieve provenance-aware evidence records."""
        if not 1 <= limit <= 1000:
            raise ValueError("limit must be between 1 and 1000")
        for value, name in ((start_time, "start_time"), (end_time, "end_time"), (as_of, "as_of")):
            if value is not None and (value.tzinfo is None or value.utcoffset() is None):
                raise ValueError(f"{name} must be timezone-aware")
        if start_time and end_time and start_time > end_time:
            raise ValueError("start_time must be <= end_time")
        if fresh_only and as_of is None:
            as_of = datetime.now(timezone.utc)
        clauses: list[str] = []
        params: list[str | int] = []
        for column, value in (("underlying", underlying), ("category", category), ("source_id", source_id)):
            if value is not None:
                clauses.append(f"{column} = ?")
                params.append(value)
        if start_time is not None:
            clauses.append("observed_at IS NOT NULL AND observed_at >= ?")
            params.append(_timestamp_text(start_time))
        if end_time is not None:
            clauses.append("observed_at IS NOT NULL AND observed_at <= ?")
            params.append(_timestamp_text(end_time))
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._connect() as connection:
            self._initialize_evidence(connection)
            rows = connection.execute(
                "SELECT payload_json FROM research_evidence" + where +
                " ORDER BY COALESCE(observed_at, retrieved_at) DESC, evidence_id ASC",
                params,
            ).fetchall()
        requested_tags = set(tags)
        records: list[ResearchEvidence] = []
        for row in rows:
            record = ResearchEvidence.from_dict(json.loads(row["payload_json"]))
            if requested_tags and not requested_tags.issubset(record.tags):
                continue
            if fresh_only and not record.is_fresh(as_of=as_of):
                continue
            records.append(record)
            if len(records) >= limit:
                break
        return records

    def list_recent(self, account_id: str, limit: int = 50) -> list[OrderIntentRecord]:
        if limit < 1 or limit > 500:
            raise ValueError("limit must be between 1 and 500")
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM order_intents WHERE account_id = ? "
                "ORDER BY created_at DESC LIMIT ?",
                (account_id, limit),
            ).fetchall()
        return [self._to_record(row) for row in rows]


def _timestamp_text(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("timestamp must be timezone-aware")
    return value.astimezone(timezone.utc).isoformat()
