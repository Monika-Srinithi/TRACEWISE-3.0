"""Deterministic abstention decision policy combining Bayesian posteriors and conformal sets."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional

from tracewise.abstention.schemas import DecisionStatus
from tracewise.abstention.unknown_detector import UnknownAssessment


@dataclass(frozen=True)
class PolicyDecision:
    status: DecisionStatus
    accepted_hypothesis: Optional[str]
    explanation: str


def evaluate_decision_policy(
    *,
    assessment: UnknownAssessment,
    prediction_set: List[str],
    p_values: Dict[str, float],
    leading_bayesian_hypothesis: Optional[str],
    leading_bayesian_posterior: float,
    posterior_accept_threshold: float,
) -> PolicyDecision:
    """Apply deterministic dual-gate decision policy."""
    if assessment.is_insufficient_evidence:
        return PolicyDecision(
            status=DecisionStatus.INSUFFICIENT_EVIDENCE,
            accepted_hypothesis=None,
            explanation=assessment.reason,
        )

    if assessment.is_unknown_or_out_of_model:
        return PolicyDecision(
            status=DecisionStatus.UNKNOWN_OR_OUT_OF_MODEL,
            accepted_hypothesis=None,
            explanation=(
                f"{assessment.reason} Closed-world Bayesian leader was "
                f"{leading_bayesian_hypothesis} (P={leading_bayesian_posterior:.4f}), "
                "which is rejected because a high closed-world posterior cannot override failed conformal fit."
            ),
        )

    if len(prediction_set) == 1:
        cand = prediction_set[0]
        p_cand = p_values[cand]
        if cand == leading_bayesian_hypothesis and leading_bayesian_posterior >= posterior_accept_threshold:
            if cand == "NORMAL":
                return PolicyDecision(
                    status=DecisionStatus.NORMAL_OPERATION,
                    accepted_hypothesis="NORMAL",
                    explanation=(
                        f"Normal operation verified: singleton conformal set ['NORMAL'] (p={p_cand:.4f}) "
                        f"and Bayesian posterior P={leading_bayesian_posterior:.4f} >= {posterior_accept_threshold:.2f}."
                    ),
                )
            return PolicyDecision(
                status=DecisionStatus.ACCEPTED_KNOWN_DIAGNOSIS,
                accepted_hypothesis=cand,
                explanation=(
                    f"Accepted known diagnosis {cand}: singleton conformal set (p={p_cand:.4f}) "
                    f"and Bayesian posterior P={leading_bayesian_posterior:.4f} >= {posterior_accept_threshold:.2f}."
                ),
            )
        return PolicyDecision(
            status=DecisionStatus.AMBIGUOUS_DIAGNOSIS,
            accepted_hypothesis=None,
            explanation=(
                f"Singleton conformal candidate {cand} (p={p_cand:.4f}) lacks sufficient Bayesian dominance "
                f"(leader={leading_bayesian_hypothesis}, P={leading_bayesian_posterior:.4f} < {posterior_accept_threshold:.2f})."
            ),
        )

    # Multiple hypotheses remain conformal-compatible
    top_str = ", ".join(f"{h}(p={p_values[h]:.3f})" for h in prediction_set[:4])
    return PolicyDecision(
        status=DecisionStatus.AMBIGUOUS_DIAGNOSIS,
        accepted_hypothesis=None,
        explanation=(
            f"Ambiguous diagnosis: {len(prediction_set)} hypotheses pass conformal gate [{top_str}]; "
            f"Bayesian leader={leading_bayesian_hypothesis} (P={leading_bayesian_posterior:.4f})."
        ),
    )
