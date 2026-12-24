"""Validates proposed simulated interventions against catalogue, bounds, and eligibility."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional

from tracewise.abstention.schemas import DecisionStatus
from tracewise.counterfactual.intervention_catalogue import INTERVENTION_BY_ID
from tracewise.counterfactual.schemas import InterventionDefinition
from tracewise.evidence_verification.schemas import EvidenceGateDecision


@dataclass(frozen=True)
class ValidationOutcome:
    valid: bool
    reason: Optional[str] = None
    definition: Optional[InterventionDefinition] = None
    merged_parameters: Optional[Dict[str, float]] = None


def validate_intervention_proposal(
    *,
    intervention_id: str,
    diagnosed_hypothesis: Optional[str],
    diagnosis_status: DecisionStatus,
    evidence_gate_decision: EvidenceGateDecision,
    parameters: Dict[str, float],
    allow_wrong_target_for_eval: bool = False,
) -> ValidationOutcome:
    """Validate eligibility, catalogue membership, parameter bounds, and hypothesis support."""
    if diagnosis_status in (
        DecisionStatus.UNKNOWN_OR_OUT_OF_MODEL,
        DecisionStatus.INSUFFICIENT_EVIDENCE,
    ):
        return ValidationOutcome(
            valid=False,
            reason=f"Diagnosis status {diagnosis_status.value} is not eligible for intervention rehearsal.",
        )

    if diagnosed_hypothesis is None or diagnosed_hypothesis == "NORMAL":
        return ValidationOutcome(
            valid=False,
            reason="No fault hypothesis diagnosed (NORMAL or None); corrective intervention not applicable.",
        )

    if evidence_gate_decision in (
        EvidenceGateDecision.EVIDENCE_ID_FAILURE,
        EvidenceGateDecision.EVIDENCE_PROVENANCE_FAILURE,
        EvidenceGateDecision.EVIDENCE_INTEGRITY_FAILURE,
    ):
        return ValidationOutcome(
            valid=False,
            reason=f"Evidence verification failed ({evidence_gate_decision.value}); cannot rehearse.",
        )

    defn = INTERVENTION_BY_ID.get(intervention_id)
    if defn is None:
        return ValidationOutcome(
            valid=False,
            reason=f"Unknown intervention_id {intervention_id!r}.",
        )
    if not defn.simulation_supported:
        return ValidationOutcome(
            valid=False,
            reason=f"Intervention {intervention_id!r} is not supported by simulation.",
        )

    merged = dict(defn.default_parameters)
    for k, v in parameters.items():
        if k not in defn.parameter_bounds:
            return ValidationOutcome(
                valid=False,
                reason=f"Unknown parameter {k!r} for intervention {intervention_id!r}.",
            )
        if not isinstance(v, (int, float)) or isinstance(v, bool):
            return ValidationOutcome(
                valid=False,
                reason=f"Parameter {k!r} must be numeric.",
            )
        merged[k] = float(v)

    for k, (lo, hi) in defn.parameter_bounds.items():
        val = merged[k]
        if not (lo <= val <= hi):
            return ValidationOutcome(
                valid=False,
                reason=f"Parameter {k!r}={val} out of bounds [{lo}, {hi}].",
            )

    if not allow_wrong_target_for_eval and diagnosed_hypothesis not in defn.supported_hypotheses:
        return ValidationOutcome(
            valid=False,
            reason=f"Intervention {intervention_id!r} does not support diagnosed hypothesis {diagnosed_hypothesis!r}.",
        )

    return ValidationOutcome(valid=True, definition=defn, merged_parameters=merged)
