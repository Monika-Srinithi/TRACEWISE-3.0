"""Candidate query generator filtering by budget, latency, duplicates, and overlap."""

from __future__ import annotations

from typing import Dict, List, Optional, Set, Tuple

from tracewise.investigation.query_catalogue import QUERY_CATALOGUE
from tracewise.investigation.schemas import QueryDefinition


def generate_candidate_queries(
    *,
    executed_query_ids: Set[str],
    observed_overlap_groups: Set[str],
    remaining_budget: float,
    max_query_latency_ms: float,
    unavailable_services: Optional[Set[str]] = None,
) -> List[Tuple[QueryDefinition, bool, Optional[str]]]:
    """Return all catalogue queries paired with (feasible, skip_reason)."""
    unavail = unavailable_services or set()
    candidates: List[Tuple[QueryDefinition, bool, Optional[str]]] = []

    for q in QUERY_CATALOGUE:
        if q.query_id in executed_query_ids:
            candidates.append((q, False, "Already executed in this investigation"))
        elif q.target_service in unavail:
            candidates.append((q, False, f"Target service {q.target_service} unavailable"))
        elif q.expected_cost > remaining_budget + 1e-9:
            candidates.append((q, False, f"Cost {q.expected_cost} exceeds remaining budget {remaining_budget:.2f}"))
        elif q.expected_latency_ms > max_query_latency_ms:
            candidates.append((q, False, f"Latency {q.expected_latency_ms}ms exceeds limit {max_query_latency_ms}ms"))
        elif q.overlap_group in observed_overlap_groups:
            candidates.append((q, False, f"Overlap group {q.overlap_group!r} already observed"))
        else:
            candidates.append((q, True, None))

    return candidates
