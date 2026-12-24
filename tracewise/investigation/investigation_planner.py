"""Investigation planner: generates and ranks feasible read-only queries."""

from __future__ import annotations

from typing import Dict, List, Literal, Optional, Set

from tracewise.investigation.candidate_generator import generate_candidate_queries
from tracewise.investigation.config import InvestigationConfig
from tracewise.investigation.query_ranker import rank_queries
from tracewise.investigation.schemas import QueryRankItem
from tracewise.twin.fingerprint_model import TwinFingerprintModel


class InvestigationPlanner:
    """Plans the next-best read-only investigation query."""

    def __init__(
        self,
        model: TwinFingerprintModel,
        config: Optional[InvestigationConfig] = None,
    ) -> None:
        self.model = model
        self.cfg = config or InvestigationConfig()

    def plan_next(
        self,
        *,
        posteriors: Dict[str, float],
        executed_query_ids: Set[str],
        observed_overlap_groups: Set[str],
        remaining_budget: float,
        selection_policy: Literal["cost_aware_ig", "ig_only", "fixed_priority", "random"] = "cost_aware_ig",
        unavailable_services: Optional[Set[str]] = None,
        seed: int = 42,
    ) -> List[QueryRankItem]:
        candidates = generate_candidate_queries(
            executed_query_ids=executed_query_ids,
            observed_overlap_groups=observed_overlap_groups,
            remaining_budget=remaining_budget,
            max_query_latency_ms=self.cfg.max_query_latency_ms,
            unavailable_services=unavailable_services,
        )
        return rank_queries(
            candidates=candidates,
            posteriors=posteriors,
            model=self.model,
            selection_policy=selection_policy,
            latency_cost_weight=self.cfg.latency_cost_weight,
            seed=seed,
        )
