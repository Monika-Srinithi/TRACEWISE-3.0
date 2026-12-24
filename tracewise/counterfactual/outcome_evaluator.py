"""Paired statistical comparison between baseline and counterfactual twin outcomes."""

from __future__ import annotations

import math
from typing import Dict, List

import numpy as np
from scipy import stats

from tracewise.counterfactual.config import CounterfactualConfig, DEFAULT_CONFIG
from tracewise.counterfactual.schemas import MetricComparison, SimulationOutcome

METRIC_DIRECTIONS: Dict[str, str] = {
    "producer_gen_rate": "higher_is_better",
    "validator_invalid_rate": "lower_is_better",
    "broker_dead_letter_rate": "lower_is_better",
    "broker_pending_count__mean": "lower_is_better",
    "broker_pending_count__slope": "lower_is_better",
    "consumer_latency_p99_ms__max": "lower_is_better",
    "validator_error_rate__mean": "lower_is_better",
    "processor_latency_p99_ms__max": "lower_is_better",
    "processor_to_consumer_latency_ratio": "lower_is_better",
    "unhealthy_service_count__mean": "lower_is_better",
}


def evaluate_outcomes(
    baseline: SimulationOutcome,
    intervention: SimulationOutcome,
    config: CounterfactualConfig = DEFAULT_CONFIG,
) -> List[MetricComparison]:
    """Compute paired metric comparisons and 95% confidence intervals."""
    if baseline.n_repetitions != intervention.n_repetitions:
        raise ValueError("Baseline and intervention outcomes must have equal repetition counts.")
    n = baseline.n_repetitions
    t_crit = float(stats.t.ppf(0.975, df=n - 1)) if n > 1 else 1.96

    comparisons: List[MetricComparison] = []
    for metric, direction in METRIC_DIRECTIONS.items():
        if metric not in baseline.mean_metrics or metric not in intervention.mean_metrics:
            continue
        base_vals = np.array([obs.metrics[metric] for obs in baseline.observations], dtype=float)
        cf_vals = np.array([obs.metrics[metric] for obs in intervention.observations], dtype=float)
        diffs = cf_vals - base_vals

        base_mean = float(np.mean(base_vals))
        cf_mean = float(np.mean(cf_vals))
        abs_change = float(np.mean(diffs))
        paired_std = float(np.std(diffs, ddof=1)) if n > 1 else 0.0
        se = paired_std / math.sqrt(n) if n > 0 else 0.0
        ci_low = abs_change - t_crit * se
        ci_high = abs_change + t_crit * se

        rel_pct = (abs_change / abs(base_mean) * 100.0) if abs(base_mean) > 1e-6 else 0.0
        if paired_std > 1e-9:
            cohens_d = abs_change / paired_std
        elif abs(abs_change) > 1e-9:
            cohens_d = 10.0 if abs_change > 0 else -10.0
        else:
            cohens_d = 0.0

        significant = (ci_low > 1e-6) or (ci_high < -1e-6)
        improved = False
        regressed = False
        if direction == "higher_is_better" and significant:
            improved = abs_change > 0 and abs(cohens_d) >= config.min_target_improvement_effect_size
            regressed = abs_change < 0
        elif direction == "lower_is_better" and significant:
            improved = abs_change < 0 and abs(cohens_d) >= config.min_target_improvement_effect_size
            regressed = abs_change > 0

        comparisons.append(
            MetricComparison(
                metric=metric,
                direction=direction,
                baseline_mean=round(base_mean, 6),
                intervention_mean=round(cf_mean, 6),
                absolute_change=round(abs_change, 6),
                relative_change_pct=round(rel_pct, 3),
                paired_std=round(paired_std, 6),
                ci95_low=round(ci_low, 6),
                ci95_high=round(ci_high, 6),
                cohens_d=round(cohens_d, 4),
                improved=improved,
                regressed=regressed,
            )
        )
    return comparisons
