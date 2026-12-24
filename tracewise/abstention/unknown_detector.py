"""Out-of-model unknown-fault assessment vs insufficient-evidence distinction."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Literal


@dataclass(frozen=True)
class UnknownAssessment:
    is_insufficient_evidence: bool
    is_unknown_or_out_of_model: bool
    evidence_quality: Literal["ADEQUATE", "DEGRADED", "INSUFFICIENT"]
    reason: str


def assess_unknown_risk(
    *,
    prediction_set: List[str],
    p_values: Dict[str, float],
    observation_coverage: float,
    sample_count: int,
    min_coverage: float,
) -> UnknownAssessment:
    """Distinguish insufficient telemetry from genuine out-of-model behaviour."""
    if sample_count <= 0 or observation_coverage < min_coverage:
        return UnknownAssessment(
            is_insufficient_evidence=True,
            is_unknown_or_out_of_model=False,
            evidence_quality="INSUFFICIENT",
            reason=(
                f"Observation coverage {observation_coverage:.2f} (samples={sample_count}) "
                f"below minimum {min_coverage:.2f}."
            ),
        )

    quality: Literal["ADEQUATE", "DEGRADED"] = "ADEQUATE" if observation_coverage >= 0.80 else "DEGRADED"
    if len(prediction_set) == 0:
        max_p = max(p_values.values()) if p_values else 0.0
        return UnknownAssessment(
            is_insufficient_evidence=False,
            is_unknown_or_out_of_model=True,
            evidence_quality=quality,
            reason=(
                f"Telemetry coverage is {observation_coverage:.2f} ({quality}), "
                f"but no known hypothesis passed conformal compatibility (max p-value={max_p:.4f})."
            ),
        )

    return UnknownAssessment(
        is_insufficient_evidence=False,
        is_unknown_or_out_of_model=False,
        evidence_quality=quality,
        reason=f"Telemetry coverage {observation_coverage:.2f} ({quality}); {len(prediction_set)} conformal candidate(s).",
    )
