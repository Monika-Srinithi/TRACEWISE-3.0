"""Counterfactual decision analyzer combining efficacy and safety checks."""

from __future__ import annotations

from typing import Dict, List, Tuple

from tracewise.counterfactual.config import CounterfactualConfig, DEFAULT_CONFIG
from tracewise.counterfactual.schemas import (
    InterventionDecision,
    MetricComparison,
    SafetyAssessment,
    SafetyVerdict,
)
from tracewise.counterfactual.simulation_state import parse_active_faults

_FAULT_PRIMARY_METRICS: Dict[str, List[str]] = {
    "producer_slowdown": ["producer_gen_rate"],
    "broker_backlog": ["broker_pending_count__mean", "broker_pending_count__slope"],
    "consumer_slowdown": ["consumer_latency_p99_ms__max", "broker_pending_count__mean"],
    "schema_corruption": [
        "validator_error_rate__mean",
        "validator_invalid_rate",
        "broker_dead_letter_rate",
    ],
    "processor_slowdown": ["processor_latency_p99_ms__max"],
}


def analyze_rehearsal(
    comparisons: List[MetricComparison],
    safety: SafetyAssessment,
    scenario_hypothesis: str,
    intervention_id: str,
    config: CounterfactualConfig = DEFAULT_CONFIG,
) -> Tuple[InterventionDecision, str]:
    """Determine final rehearsal decision from safety assessment and target metric efficacy."""
    if safety.verdict == SafetyVerdict.UNSAFE_IN_SIMULATION:
        return (
            InterventionDecision.UNSAFE_INTERVENTION,
            f"Rejected as UNSAFE_INTERVENTION: {safety.rationale}",
        )
    if safety.verdict == SafetyVerdict.INCONCLUSIVE_SAFETY:
        return (
            InterventionDecision.REHEARSAL_INCONCLUSIVE,
            f"Inconclusive rehearsal: {safety.rationale}",
        )

    active_faults = parse_active_faults(scenario_hypothesis)
    target_metrics: List[str] = []
    for fault in active_faults:
        target_metrics.extend(_FAULT_PRIMARY_METRICS.get(fault, []))

    by_metric = {c.metric: c for c in comparisons}
    improved_targets = [
        m for m in dict.fromkeys(target_metrics)
        if m in by_metric and by_metric[m].improved
    ]

    if not improved_targets:
        return (
            InterventionDecision.REHEARSAL_REJECTED,
            f"Intervention {intervention_id} produced no statistically significant improvement "
            f"on target metrics ({', '.join(dict.fromkeys(target_metrics))}) for {scenario_hypothesis}.",
        )

    summary_parts = [
        f"{m} ({by_metric[m].absolute_change:+.4f}, d={by_metric[m].cohens_d:+.2f})"
        for m in improved_targets
    ]
    return (
        InterventionDecision.REHEARSAL_APPROVED,
        f"Approved in isolated twin simulation: improved {', '.join(summary_parts)} "
        f"with zero hard safety violations.",
    )
