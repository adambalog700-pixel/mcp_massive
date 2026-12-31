"""Read-only liquidity research agent over normalized market data.

The agent consumes a caller-provided normalized batch. It performs no network
calls and returns evidence only; the risk engine remains the sole decision gate.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from .liquidity import LiquidityPolicy, evaluate_contract_liquidity
from .market_data import NormalizedMarketDataBatch
from .research import EvidenceType, ResearchEvidence
from .research_agents import ResearchAgent, ResearchRequest, validate_evidence_batch


@dataclass(frozen=True, slots=True)
class LiquidityEvidenceAgent:
    batch: NormalizedMarketDataBatch
    policy: LiquidityPolicy
    agent_id: str = "liquidity-evidence-agent"
    agent_version: str = "0.1.0"

    def collect(self, request: ResearchRequest) -> tuple[ResearchEvidence, ...]:
        """Convert normalized quotes to scoped liquidity observations."""
        if request.underlying != self.batch.underlying:
            raise ValueError("research request underlying does not match market-data batch")
        evidence: list[ResearchEvidence] = []
        for quote in self.batch.quotes:
            decision = evaluate_contract_liquidity(
                quote, self.policy, as_of=request.as_of.date()
            )
            midpoint = quote.midpoint
            spread = quote.spread_fraction
            finding = (
                f"Liquidity screen eligible={decision.eligible}; "
                f"open_interest={decision.open_interest}; "
                f"open_interest_age_days={decision.open_interest_age_days}; "
                f"quote_quality_passed={quote.quote_quality_passed}; "
                f"midpoint={midpoint}; spread_fraction={spread}; "
                f"reasons={','.join(decision.reasons) or 'none'}"
            )
            evidence.append(
                ResearchEvidence(
                    evidence_id=f"{request.request_id}:{quote.symbol}:liquidity",
                    evidence_type=EvidenceType.MARKET_OBSERVATION,
                    provider=quote.provider,
                    source_id=quote.request_id or f"{quote.provider}:{quote.feed}",
                    source_reference=(
                        f"{quote.provider}://market-data/{quote.request_id or 'unknown'}"
                    ),
                    retrieved_at=self.batch.observed_at,
                    observed_at=quote.quote_timestamp or quote.observed_at,
                    underlying=quote.underlying,
                    instrument=quote.symbol,
                    category="liquidity",
                    tags=("options", "liquidity", quote.feed),
                    finding=finding,
                    confidence=Decimal("0.60") if not quote.is_consolidated_nbbo else Decimal("0.85"),
                    uncertainty=(
                        "Indicative or non-consolidated quote; not executable NBBO."
                        if not quote.is_consolidated_nbbo
                        else "Displayed size and open interest may change after observation."
                    ),
                    supporting_evidence_ids=(),
                    contradictory_evidence_ids=(),
                    freshness_ttl_seconds=self.policy.max_open_interest_age_days * 86400,
                    agent_id=self.agent_id,
                    agent_version=self.agent_version,
                )
            )
        return validate_evidence_batch(
            request,
            tuple(evidence),
            agent_id=self.agent_id,
            agent_version=self.agent_version,
        )


def is_research_agent(value: object) -> bool:
    """Runtime check used by future orchestration wiring; never implies approval."""
    return isinstance(value, ResearchAgent)
