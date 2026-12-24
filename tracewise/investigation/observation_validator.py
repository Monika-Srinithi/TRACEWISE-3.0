"""Validates investigation observations for schema, freshness, duplicates, and overlaps."""

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Set, Tuple

from tracewise.investigation.schemas import EvidenceObservation


def _parse_iso(ts: str) -> datetime:
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


def validate_observation(
    obs: EvidenceObservation,
    *,
    seen_keys: Set[Tuple[str, Optional_str, Optional_str]],
    observed_overlap_groups: Set[str],
    max_age_sec: float = 60.0,
    reference_time: Optional_dt = None,
) -> EvidenceObservation:
    """Validate schema, EVD ID, freshness, duplicate key, and overlap group."""
    notes = list(obs.validation_notes)

    if not obs.evidence_id.startswith("EVD_"):
        raise ValueError(f"Invalid evidence_id format: {obs.evidence_id!r}")
    if not obs.source_id:
        raise ValueError("Observation missing source_id")

    # Freshness check when reference_time is provided (live mode)
    if reference_time is not None:
        obs_dt = _parse_iso(obs.observation_timestamp)
        age = abs((reference_time - obs_dt).total_seconds())
        if age > max_age_sec:
            notes.append(f"Stale observation (age={age:.1f}s > {max_age_sec:.1f}s)")

    if obs.value is None or math.isnan(float(obs.value)) or math.isinf(float(obs.value)):
        notes.append("Missing or non-finite value")

    dup_key = (obs.query_id, obs.window_start, obs.window_end)
    is_dup = dup_key in seen_keys
    is_ovl = (not is_dup) and (obs.overlap_group in observed_overlap_groups)

    if is_dup:
        notes.append("Duplicate observation for same query/window; excluded from statistical update")
    elif is_ovl:
        notes.append(f"Overlapping group {obs.overlap_group!r}; excluded from statistical update to prevent double-counting")

    return obs.model_copy(
        update={
            "is_duplicate": is_dup,
            "is_overlapping": is_ovl,
            "validation_notes": notes,
        }
    )


Optional_str = str | None
Optional_dt = datetime | None
