"""Counterfactual intervention simulation runner using matched seeds."""

from __future__ import annotations

from typing import Dict, List, Tuple

from tracewise.counterfactual.baseline_runner import summarize_observations
from tracewise.counterfactual.counterfactual_runtime import CounterfactualTwinRuntime
from tracewise.counterfactual.schemas import SimulationObservation, SimulationOutcome, SimulationState
from tracewise.counterfactual.simulation_state import clone_state_for_intervention


def run_intervention(
    runtime: CounterfactualTwinRuntime,
    baseline_state: SimulationState,
    intervention_id: str,
    parameters: Dict[str, float],
    base_seed: int,
    n_repetitions: int,
) -> Tuple[SimulationState, SimulationOutcome]:
    """Clone baseline state, apply simulated intervention, and run matched-seed repetitions."""
    cf_state = clone_state_for_intervention(
        baseline_state=baseline_state,
        intervention_id=intervention_id,
        parameters=parameters,
    )
    seeds = [int(base_seed) + i for i in range(n_repetitions)]
    observations: List[SimulationObservation] = []
    for idx, seed in enumerate(seeds):
        metrics = runtime.simulate_repetition(cf_state, seed)
        observations.append(
            SimulationObservation(repetition_index=idx, seed=seed, metrics=metrics)
        )
    outcome = summarize_observations(
        observations=observations,
        feature_names=runtime.feature_names,
        is_baseline=False,
        seeds=seeds,
    )
    return cf_state, outcome
