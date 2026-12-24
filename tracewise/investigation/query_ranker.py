"""Query ranker supporting cost-aware IG, IG-only, fixed-priority, and random policies."""

from __future__ import annotations

import random
from typing import Dict, List, Literal, Optional, Tuple

from tracewise.investigation.cost_model import (
    compute_cost_adjusted_utility,
    compute_effective_cost,
)
from tracewise.investigation.information_gain import estimate_expected_information_gain
from tracewise.investigation.schemas import QueryDefinition, QueryRankItem
from tracewise.twin.fingerprint_model import TwinFingerprintModel


def rank_queries(
    *,
    candidates: List[Tuple[QueryDefinition, bool, Optional[str]]],
    posteriors: Dict[str, float],
    model: TwinFingerprintModel,
    selection_policy: Literal["cost_aware_ig", "ig_only", "fixed_priority", "random"] = "cost_aware_ig",
    latency_cost_weight: float = 0.25,
    seed: int = 42,
) -> List[QueryRankItem]:
    """Score and rank candidate queries according to the selected policy."""
    items: List[QueryRankItem] = []
    for q, feasible, skip_reason in candidates:
        eig = (
            estimate_expected_information_gain(posteriors=posteriors, query=q, model=model)
            if feasible
            else 0.0
        )
        eff_cost = compute_effective_cost(q, latency_cost_weight=latency_cost_weight)
        utility = compute_cost_adjusted_utility(eig, eff_cost) if feasible else 0.0
        rationale = (
            f"Skip: {skip_reason}"
            if not feasible
            else f"EIG={eig:.4f} nats, cost={q.expected_cost:.2f}, lat={q.expected_latency_ms:.0f}ms, utility={utility:.4f}"
        )
        items.append(
            QueryRankItem(
                query_id=q.query_id,
                target_service=q.target_service,
                target_feature_name=q.target_feature_name,
                expected_information_gain=eig,
                expected_cost=q.expected_cost,
                expected_latency_ms=q.expected_latency_ms,
                effective_cost=eff_cost,
                utility=utility,
                feasible=feasible,
                skip_reason=skip_reason,
                rationale=rationale,
            )
        )

    feasible_items = [it for it in items if it.feasible]
    infeasible_items = [it for it in items if not it.feasible]

    if selection_policy == "cost_aware_ig":
        feasible_items.sort(key=lambda x: (-x.utility, -x.expected_information_gain, x.query_id))
    elif selection_policy == "ig_only":
        feasible_items.sort(key=lambda x: (-x.expected_information_gain, x.effective_cost, x.query_id))
    elif selection_policy == "fixed_priority":
        # Preserve catalogue order
        pass
    elif selection_policy == "random":
        rng = random.Random(seed)
        rng.shuffle(feasible_items)
    else:
        raise ValueError(f"Unsupported selection_policy: {selection_policy!r}")

    return feasible_items + infeasible_items
