"""Explicit catalogue of supported simulated corrective interventions."""

from __future__ import annotations

from typing import Dict, List

from tracewise.counterfactual.schemas import InterventionDefinition
from tracewise.twin.config import ALL_FAULT_HYPOTHESES, PAIR_FAULTS, pair_hypothesis_id

INTERVENTION_CATALOGUE: List[InterventionDefinition] = [
    InterventionDefinition(
        intervention_id="INT_RESTORE_PRODUCER_RATE",
        target_component="producer",
        supported_hypotheses=[h for h in ALL_FAULT_HYPOTHESES if "producer_slowdown" in h],
        description="Restore simulated producer emission interval to normal baseline rate.",
        default_parameters={"restore_fraction": 1.0},
        parameter_bounds={"restore_fraction": [0.1, 1.0]},
        expected_effects={"producer_gen_rate": "UP"},
        possible_side_effects=["Increased downstream load if consumer/broker remain degraded."],
        resource_cost=1.0,
    ),
    InterventionDefinition(
        intervention_id="INT_INCREASE_BROKER_DRAIN",
        target_component="broker",
        supported_hypotheses=[h for h in ALL_FAULT_HYPOTHESES if "broker_backlog" in h],
        description="Restore simulated broker message visibility / drain rate.",
        default_parameters={"restore_fraction": 1.0},
        parameter_bounds={"restore_fraction": [0.1, 1.0]},
        expected_effects={"broker_pending_count__mean": "DOWN"},
        possible_side_effects=["Temporary burst on consumer/processor during backlog drain."],
        resource_cost=1.5,
    ),
    InterventionDefinition(
        intervention_id="INT_RESTORE_CONSUMER_INTERVAL",
        target_component="consumer",
        supported_hypotheses=[h for h in ALL_FAULT_HYPOTHESES if "consumer_slowdown" in h],
        description="Restore simulated consumer processing interval to normal baseline.",
        default_parameters={"restore_fraction": 1.0},
        parameter_bounds={"restore_fraction": [0.1, 1.0]},
        expected_effects={"consumer_latency_p99_ms__max": "DOWN"},
        possible_side_effects=[],
        resource_cost=1.2,
    ),
    InterventionDefinition(
        intervention_id="INT_RESTORE_SCHEMA_CONFIG",
        target_component="schema_validator",
        supported_hypotheses=[h for h in ALL_FAULT_HYPOTHESES if "schema_corruption" in h],
        description="Restore approved shipment event schema compatibility in simulation.",
        default_parameters={"restore_fraction": 1.0},
        parameter_bounds={"restore_fraction": [0.1, 1.0]},
        expected_effects={"validator_error_rate__mean": "DOWN", "broker_dead_letter_rate": "DOWN"},
        possible_side_effects=[],
        resource_cost=1.0,
    ),
    InterventionDefinition(
        intervention_id="INT_RESTORE_PROCESSOR_CAPACITY",
        target_component="processor",
        supported_hypotheses=[h for h in ALL_FAULT_HYPOTHESES if "processor_slowdown" in h],
        description="Restore simulated operational processor execution capacity.",
        default_parameters={"restore_fraction": 1.0},
        parameter_bounds={"restore_fraction": [0.1, 1.0]},
        expected_effects={"processor_latency_p99_ms__max": "DOWN"},
        possible_side_effects=[],
        resource_cost=1.5,
    ),
    InterventionDefinition(
        intervention_id="INT_MULTI_COMPONENT_FIX",
        target_component="multi_service",
        supported_hypotheses=[pair_hypothesis_id(a, b) for a, b in PAIR_FAULTS],
        description="Coordinated multi-component simulated restoration for diagnosed pair faults.",
        default_parameters={"restore_fraction": 1.0},
        parameter_bounds={"restore_fraction": [0.1, 1.0]},
        expected_effects={"all_faulted_metrics": "RESTORED"},
        possible_side_effects=["Higher simulated coordination cost."],
        resource_cost=2.5,
    ),
    InterventionDefinition(
        intervention_id="INT_NEGATIVE_CONTROL_NOOP",
        target_component="none",
        supported_hypotheses=list(ALL_FAULT_HYPOTHESES),
        description="Negative control: applies zero corrective change to verify counterfactual sensitivity.",
        default_parameters={"restore_fraction": 0.0},
        parameter_bounds={"restore_fraction": [0.0, 0.0]},
        expected_effects={},
        possible_side_effects=["Fails to resolve active fault."],
        resource_cost=0.1,
    ),
    InterventionDefinition(
        intervention_id="INT_AGGRESSIVE_BROKER_FLUSH",
        target_component="broker",
        supported_hypotheses=[h for h in ALL_FAULT_HYPOTHESES if "broker_backlog" in h],
        description="Aggressive unthrottled flush that clears backlog but induces downstream processor latency regression.",
        default_parameters={"restore_fraction": 1.0, "downstream_latency_spike_ms": 140.0},
        parameter_bounds={"restore_fraction": [0.5, 1.0], "downstream_latency_spike_ms": [60.0, 400.0]},
        expected_effects={"broker_pending_count__mean": "DOWN"},
        possible_side_effects=["Severe downstream processor latency regression (>50ms)."],
        resource_cost=1.8,
    ),
]

INTERVENTION_BY_ID: Dict[str, InterventionDefinition] = {
    i.intervention_id: i for i in INTERVENTION_CATALOGUE
}
