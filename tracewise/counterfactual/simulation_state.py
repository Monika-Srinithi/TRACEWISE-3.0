"""Isolated simulation state management for counterfactual rehearsal."""

from __future__ import annotations

from typing import Dict, List

from tracewise.counterfactual.schemas import SimulationState
from tracewise.twin.config import PAIR_FAULTS, SINGLE_FAULTS, pair_hypothesis_id


def parse_active_faults(hypothesis_id: str) -> List[str]:
    """Decompose a hypothesis identifier into its constituent single fault IDs."""
    if hypothesis_id == "NORMAL":
        return []
    if hypothesis_id in SINGLE_FAULTS:
        return [hypothesis_id]
    for f1, f2 in PAIR_FAULTS:
        if pair_hypothesis_id(f1, f2) == hypothesis_id:
            return [f1, f2]
    raise ValueError(f"Unsupported scenario hypothesis for counterfactual simulation: {hypothesis_id}")


def create_initial_state(scenario_hypothesis: str) -> SimulationState:
    """Create an isolated baseline simulation state for a diagnosed scenario."""
    active_faults = parse_active_faults(scenario_hypothesis)
    return SimulationState(
        scenario_hypothesis=scenario_hypothesis,
        active_faults=active_faults,
        applied_intervention_id=None,
        intervention_parameters={},
        is_baseline=True,
    )


def clone_state_for_intervention(
    baseline_state: SimulationState,
    intervention_id: str,
    parameters: Dict[str, float],
) -> SimulationState:
    """Create an independent counterfactual state copy without mutating baseline_state."""
    cloned = baseline_state.model_copy(deep=True)
    cloned.applied_intervention_id = intervention_id
    cloned.intervention_parameters = dict(parameters)
    cloned.is_baseline = False
    return cloned
