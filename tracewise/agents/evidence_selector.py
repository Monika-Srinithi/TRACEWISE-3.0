"""Catalogue-driven relevant read-only evidence selection for the TRACEWISE agent orchestrator."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Sequence, Set

from tracewise.investigation.query_catalogue import QUERY_CATALOGUE
from tracewise.investigation.schemas import QueryDefinition


def select_relevant_queries(
    target_hypotheses: Sequence[str],
    *,
    catalogue: Sequence[QueryDefinition] = QUERY_CATALOGUE,
    max_queries: int = 5,
) -> List[QueryDefinition]:
    """Select distinct-overlap-group registered read-only queries relevant to target_hypotheses.

    Strictly uses Phase 6 QUERY_CATALOGUE metadata (no hardcoded fixture IDs).
    Deduplicates by overlap_group, preferring HTTP GET over SQL_RO and lower expected_cost.
    """
    hyps: Set[str] = {h for h in target_hypotheses if h and h != "NORMAL" and not h.startswith("UNKNOWN::")}
    candidates = [
        q for q in catalogue
        if hyps and any(h in hyps for h in q.supported_hypotheses)
    ]

    if not candidates:
        # Fallback for NORMAL/UNKNOWN: read-only platform health + broker queue context
        candidates = [q for q in catalogue if q.query_id in ("Q_TELEMETRY_HEALTH", "Q_BROKER_QUEUE")]

    # Prefer HTTP GET over SQL_RO, then lower expected_cost, then deterministic query_id
    ranked = sorted(
        candidates,
        key=lambda q: (0 if q.method == "GET" else 1, q.expected_cost, q.query_id),
    )

    selected: List[QueryDefinition] = []
    seen_groups: Set[str] = set()
    for q in ranked:
        if q.overlap_group in seen_groups:
            continue
        seen_groups.add(q.overlap_group)
        selected.append(q)
        if len(selected) >= max_queries:
            break
    return selected


def make_evidence_id(experiment_id: str, index: int) -> str:
    """Build a unique Phase 7-compliant evidence ID matching ^EVD_[A-Z0-9_]{4,32}$."""
    clean = re.sub(r"[^A-Za-z0-9_]", "_", experiment_id).upper().strip("_")[:22]
    if len(clean) < 2:
        clean = "INCIDENT"
    return f"EVD_{clean}_{index:02d}"


def build_evidence_record_from_observation(
    *,
    experiment_id: str,
    index: int,
    query_def: QueryDefinition,
    obs: Dict[str, Any],
) -> Optional[Dict[str, Any]]:
    """Convert an actual Phase 6 EvidenceObservation dict into a Phase 7 EvidenceRecord dict.

    Returns None if the observation lacks a valid source_id or numeric value (never fabricates data).
    """
    source_id = obs.get("source_id")
    value = obs.get("value")
    ts = obs.get("observation_timestamp")
    if not source_id or value is None or not ts:
        return None
    return {
        "evidence_id": make_evidence_id(experiment_id, index),
        "investigation_id": experiment_id,
        "query_id": obs.get("query_id") or query_def.query_id,
        "source_service": query_def.target_service,
        "source_id": str(source_id),
        "metric_name": obs.get("metric_name") or query_def.metric_name,
        "target_feature_name": obs.get("target_feature_name") or query_def.target_feature_name,
        "value": float(value),
        "observation_timestamp": str(ts),
        "window_start": obs.get("window_start"),
        "window_end": obs.get("window_end"),
        "data_version": "1.0",
        "overlap_group": obs.get("overlap_group") or query_def.overlap_group,
    }
