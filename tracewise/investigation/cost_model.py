"""Cost model normalizing resource cost and expected latency."""

from __future__ import annotations

from tracewise.investigation.schemas import QueryDefinition


def compute_effective_cost(
    query: QueryDefinition,
    *,
    latency_cost_weight: float = 0.25,
) -> float:
    """Compute normalized effective cost: resource_cost + weight * (latency_ms / 100.0)."""
    eff = query.expected_cost + latency_cost_weight * (query.expected_latency_ms / 100.0)
    return round(max(eff, 0.1), 6)


def compute_cost_adjusted_utility(eig: float, effective_cost: float) -> float:
    """Compute Utility(Q) = IG(Q) / EffectiveCost(Q)."""
    return round(eig / max(effective_cost, 0.1), 6)
