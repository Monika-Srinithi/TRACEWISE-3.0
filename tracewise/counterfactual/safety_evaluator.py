"""Safety constraint evaluation for counterfactual twin outcomes."""

from __future__ import annotations

from typing import Dict, List

from tracewise.counterfactual.config import CounterfactualConfig, DEFAULT_CONFIG
from tracewise.counterfactual.schemas import MetricComparison, SafetyAssessment, SafetyVerdict


def evaluate_safety(
    comparisons: List[MetricComparison],
    n_repetitions: int,
    config: CounterfactualConfig = DEFAULT_CONFIG,
    normal_means: Dict[str, float] | None = None,
) -> SafetyAssessment:
    """Evaluate hard safety bounds and soft regression warnings on counterfactual outcomes.

    A hard safety violation occurs only when the counterfactual outcome degrades
    a metric beyond the allowed margin relative to *both* the pre-intervention
    baseline and the normal operating envelope (so restoring starved load back
    to normal is not misclassified as an unsafe regression).
    """
    by_metric: Dict[str, MetricComparison] = {c.metric: c for c in comparisons}
    norm = normal_means or {}
    hard_violations: List[str] = []
    warnings: List[str] = []

    if n_repetitions < config.min_repetitions:
        return SafetyAssessment(
            verdict=SafetyVerdict.INCONCLUSIVE_SAFETY,
            hard_violations=[],
            warnings=[f"Insufficient repetitions: {n_repetitions} < {config.min_repetitions}."],
            rationale="Insufficient simulation repetitions to establish safety.",
        )

    for lat_metric in ("consumer_latency_p99_ms__max", "processor_latency_p99_ms__max"):
        comp = by_metric.get(lat_metric)
        if comp:
            ref = max(comp.baseline_mean, norm.get(lat_metric, comp.baseline_mean))
            excess = comp.intervention_mean - ref
            if excess > config.max_latency_regression_ms:
                hard_violations.append(
                    f"{lat_metric} exceeded safe envelope by +{excess:.2f}ms "
                    f"(limit +{config.max_latency_regression_ms:.2f}ms)"
                )

    for err_metric in ("validator_error_rate__mean", "validator_invalid_rate", "broker_dead_letter_rate"):
        comp = by_metric.get(err_metric)
        if comp:
            ref = max(comp.baseline_mean, norm.get(err_metric, comp.baseline_mean))
            excess = comp.intervention_mean - ref
            if excess > config.max_error_rate_increase:
                hard_violations.append(
                    f"{err_metric} exceeded safe envelope by +{excess:.4f} "
                    f"(limit +{config.max_error_rate_increase:.4f})"
                )

    backlog = by_metric.get("broker_pending_count__mean")
    if backlog:
        ref = max(backlog.baseline_mean, norm.get("broker_pending_count__mean", backlog.baseline_mean))
        excess = backlog.intervention_mean - ref
        if excess > config.max_backlog_regression:
            hard_violations.append(
                f"broker_pending_count__mean exceeded safe envelope by +{excess:.2f} "
                f"(limit +{config.max_backlog_regression:.2f})"
            )

    prod = by_metric.get("producer_gen_rate")
    if prod:
        ref = min(prod.baseline_mean, norm.get("producer_gen_rate", prod.baseline_mean))
        drop = ref - prod.intervention_mean
        if drop > config.max_throughput_drop_rps:
            hard_violations.append(
                f"producer_gen_rate dropped below safe envelope by {drop:.3f} rps "
                f"(limit {config.max_throughput_drop_rps:.3f} rps)"
            )

    unhealthy = by_metric.get("unhealthy_service_count__mean")
    if unhealthy:
        ref = max(unhealthy.baseline_mean, norm.get("unhealthy_service_count__mean", unhealthy.baseline_mean))
        excess = unhealthy.intervention_mean - ref
        if excess > config.max_unhealthy_service_increase:
            hard_violations.append(
                f"unhealthy_service_count__mean exceeded safe envelope by +{excess:.3f} "
                f"(limit +{config.max_unhealthy_service_increase:.3f})"
            )

    for comp in comparisons:
        if comp.regressed:
            warnings.append(
                f"Metric {comp.metric} showed statistically significant regression "
                f"({comp.absolute_change:+.4f})."
            )

    if hard_violations:
        return SafetyAssessment(
            verdict=SafetyVerdict.UNSAFE_IN_SIMULATION,
            hard_violations=hard_violations,
            warnings=warnings,
            rationale="Hard safety constraints violated in twin simulation: " + "; ".join(hard_violations),
        )

    return SafetyAssessment(
        verdict=SafetyVerdict.SAFE_IN_SIMULATION,
        hard_violations=[],
        warnings=warnings,
        rationale="All simulated hard safety constraints satisfied.",
    )
