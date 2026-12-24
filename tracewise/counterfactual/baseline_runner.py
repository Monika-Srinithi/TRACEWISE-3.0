"""Baseline twin simulation runner."""

from __future__ import annotations

import uuid
from typing import Dict, List

import numpy as np

from tracewise.counterfactual.counterfactual_runtime import CounterfactualTwinRuntime
from tracewise.counterfactual.schemas import SimulationObservation, SimulationOutcome, SimulationState


def summarize_observations(
    observations: List[SimulationObservation],
    feature_names: List[str],
    is_baseline: bool,
    seeds: List[int],
) -> SimulationOutcome:
    """Aggregate per-repetition observations into mean and standard deviation summaries."""
    mean_metrics: Dict[str, float] = {}
    std_metrics: Dict[str, float] = {}
    n = len(observations)
    for feat in feature_names:
        vals = np.array([obs.metrics[feat] for obs in observations], dtype=float)
        mean_metrics[feat] = round(float(np.mean(vals)), 6)
        std_metrics[feat] = round(float(np.std(vals, ddof=1)) if n > 1 else 0.0, 6)

    prefix = "base" if is_baseline else "cf"
    return SimulationOutcome(
        outcome_id=f"{prefix}_{uuid.uuid4().hex[:10]}",
        is_baseline=is_baseline,
        n_repetitions=n,
        seeds=seeds,
        mean_metrics=mean_metrics,
        std_metrics=std_metrics,
        observations=observations,
    )


def run_baseline(
    runtime: CounterfactualTwinRuntime,
    baseline_state: SimulationState,
    base_seed: int,
    n_repetitions: int,
) -> SimulationOutcome:
    """Execute deterministic baseline twin repetitions without any intervention."""
    seeds = [int(base_seed) + i for i in range(n_repetitions)]
    observations: List[SimulationObservation] = []
    for idx, seed in enumerate(seeds):
        metrics = runtime.simulate_repetition(baseline_state, seed)
        observations.append(
            SimulationObservation(repetition_index=idx, seed=seed, metrics=metrics)
        )
    return summarize_observations(
        observations=observations,
        feature_names=runtime.feature_names,
        is_baseline=True,
        seeds=seeds,
    )
