"""Deterministic diagnosis-to-intervention catalogue mapping and grounded operational playbooks.

Uses ONLY existing interventions from tracewise.counterfactual.intervention_catalogue.
Explicitly excludes negative controls and intentionally unsafe test interventions.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from tracewise.counterfactual.intervention_catalogue import (
    INTERVENTION_BY_ID,
    INTERVENTION_CATALOGUE,
)
from tracewise.counterfactual.schemas import InterventionDefinition
from tracewise.remediation.schemas import RecommendedIntervention
from tracewise.twin.config import ALL_FAULT_HYPOTHESES, PAIR_FAULTS, pair_hypothesis_id

EXCLUDED_INTERVENTIONS: Dict[str, str] = {
    "INT_NEGATIVE_CONTROL_NOOP": (
        "Negative control that applies zero corrective change; used only to test counterfactual sensitivity."
    ),
    "INT_AGGRESSIVE_BROKER_FLUSH": (
        "Intentionally unsafe test intervention that induces severe downstream processor latency regression "
        "(+87.41 ms above safe envelope in Phase 8 evaluation)."
    ),
}

# Verified discrepancy between Phase 2 fault_injector/catalogue.py and Phase 8 intervention_catalogue.py
SCHEMA_CORRUPTION_DISCREPANCY_NOTE = (
    "Target discrepancy documented: Phase 2 fault_injector/catalogue.py injects 'schema_corruption' at "
    "target_service='producer' (corrupting generated shipment events), whereas Phase 8 "
    "INTERVENTION_CATALOGUE defines INT_RESTORE_SCHEMA_CONFIG with target_component='schema_validator'. "
    "Operational review, validation, and rollback MUST inspect both 'producer' event schema generation "
    "and 'schema_validator' validation rules."
)

# Deterministic hypothesis -> single eligible Phase 8 intervention ID
ELIGIBLE_INTERVENTION_BY_HYPOTHESIS: Dict[str, str] = {
    "producer_slowdown": "INT_RESTORE_PRODUCER_RATE",
    "broker_backlog": "INT_INCREASE_BROKER_DRAIN",
    "consumer_slowdown": "INT_RESTORE_CONSUMER_INTERVAL",
    "schema_corruption": "INT_RESTORE_SCHEMA_CONFIG",
    "processor_slowdown": "INT_RESTORE_PROCESSOR_CAPACITY",
    **{pair_hypothesis_id(a, b): "INT_MULTI_COMPONENT_FIX" for a, b in PAIR_FAULTS},
}

KNOWN_DISCREPANCIES: List[str] = [SCHEMA_CORRUPTION_DISCREPANCY_NOTE]


@dataclass(frozen=True)
class GroundedPlaybook:
    affected_services: Tuple[str, ...]
    risks: Tuple[str, ...]
    side_effects: Tuple[str, ...]
    blast_radius: Tuple[str, ...]
    preconditions: Tuple[str, ...]
    validation_procedure: Tuple[str, ...]
    acceptance_criteria: Tuple[str, ...]
    monitoring_requirements: Tuple[str, ...]
    rollback_triggers: Tuple[str, ...]
    rollback_procedure: Tuple[str, ...]
    discrepancy_note: Optional[str] = None


_SINGLE_PLAYBOOKS: Dict[str, GroundedPlaybook] = {
    "producer_slowdown": GroundedPlaybook(
        affected_services=("producer", "broker", "consumer", "processor"),
        risks=(
            "Restoring full emission rate may temporarily increase queue depth and consumer/processor load.",
            "Simulation estimate is based on steady-state Gaussian twin (not discrete-event burst queueing).",
        ),
        side_effects=(
            "Downstream services return from starved low-load latency toward normal operating latency.",
        ),
        blast_radius=(
            "producer (primary emitter)",
            "broker shipment_events stream (downstream ingestion)",
            "consumer & processor (downstream load restoration)",
        ),
        preconditions=(
            "Human operator has reviewed Phase 5 singleton diagnosis and Phase 7 verified manifest.",
            "Downstream broker, consumer, and processor health status verified UP via read-only telemetry.",
            "Current producer configuration snapshot recorded for rollback.",
        ),
        validation_procedure=(
            "In a human-authorized change window, observe producer_throughput_rps for 3 consecutive scrape intervals.",
            "Verify broker_pending_count__mean remains within safe envelope without runaway growth.",
            "Confirm consumer and processor p99 latencies stabilize near normal baseline without error spikes.",
        ),
        acceptance_criteria=(
            "producer_gen_rate recovers toward normal operating envelope.",
            "unhealthy_service_count__mean == 0.",
            "No sustained increase in validator_error_rate__mean or broker_dead_letter_rate.",
        ),
        monitoring_requirements=(
            "producer.throughput_rps (15s window)",
            "broker.pending_count & queue_backlog",
            "consumer.latency_p99_ms & processor.latency_p99_ms",
            "telemetry /services/health matrix",
        ),
        rollback_triggers=(
            "broker_pending_count exceeds baseline + 3.0 persistently across 3 checks.",
            "consumer or processor p99 latency exceeds safe envelope (+50.0 ms above max(baseline, normal)).",
            "Any service transitions out of UP health status.",
        ),
        rollback_procedure=(
            "Reapply the saved pre-change producer emission rate configuration (manual operator action).",
            "Confirm downstream queue backlog and latencies return to pre-change levels.",
            "Record incident outcome and re-run read-only diagnostic verification.",
        ),
    ),
    "broker_backlog": GroundedPlaybook(
        affected_services=("broker", "consumer", "processor"),
        risks=(
            "Increasing broker drain rate can create a transient burst of events hitting consumer and processor.",
            "Do NOT substitute INT_AGGRESSIVE_BROKER_FLUSH (rejected in Phase 8 for +87.41 ms processor spike).",
        ),
        side_effects=(
            "Temporary downstream latency and throughput surge while accumulated pending messages clear.",
        ),
        blast_radius=(
            "broker shipment_events stream (primary queue)",
            "consumer (receives drained backlog)",
            "processor (receives downstream validated events)",
        ),
        preconditions=(
            "Confirm consumer and processor services are UP and have headroom before draining.",
            "Capture current broker visibility/drain settings and pending_count baseline.",
            "Verify Phase 7 evidence manifest and Phase 8 SAFE_IN_SIMULATION rehearsal report.",
        ),
        validation_procedure=(
            "Monitor broker_pending_count__mean and slope via read-only Q_BROKER_QUEUE across draining window.",
            "Confirm processor_latency_p99_ms__max stays within +50.0 ms of max(baseline, normal).",
            "Check broker dead-letter count remains stable (no unexpected poison-message spike).",
        ),
        acceptance_criteria=(
            "broker_pending_count__mean trends downward and clears backlog.",
            "processor_latency_p99_ms__max and consumer_latency_p99_ms__max stay within safe envelope.",
            "unhealthy_service_count__mean == 0.",
        ),
        monitoring_requirements=(
            "broker.pending_count & pending slope (Q_BROKER_QUEUE)",
            "broker.dead_letter_count (Q_BROKER_DLQ)",
            "consumer.latency_p99_ms (Q_CONSUMER_LAT)",
            "processor.latency_p99_ms (Q_PROCESSOR_LAT)",
        ),
        rollback_triggers=(
            "processor_latency_p99_ms__max exceeds safe envelope by > +50.0 ms.",
            "validator_error_rate or broker_dead_letter_rate increases by > +0.03.",
            "Any downstream service becomes unhealthy.",
        ),
        rollback_procedure=(
            "Restore the saved broker visibility/drain configuration to throttle drain rate (manual operator action).",
            "Allow downstream consumer and processor queues to stabilize.",
            "Log rollback rationale and evaluate staged drain fraction (< 1.0) in isolated Phase 8 rehearsal.",
        ),
    ),
    "consumer_slowdown": GroundedPlaybook(
        affected_services=("consumer", "broker", "processor"),
        risks=(
            "Faster consumer polling/processing increases event flow into schema_validator and processor.",
            "If backlog accumulated during slowdown, a brief downstream burst may occur.",
        ),
        side_effects=(
            "broker_pending_count decreases as consumer catches up; processor receives restored throughput.",
        ),
        blast_radius=(
            "consumer (primary service)",
            "broker shipment_events stream (pending backlog reduction)",
            "schema_validator & processor (downstream event rate)",
        ),
        preconditions=(
            "Verify schema_validator and processor health UP via telemetry.",
            "Snapshot current consumer processing interval configuration.",
            "Confirm Phase 5 singleton diagnosis and Phase 8 SAFE_IN_SIMULATION report.",
        ),
        validation_procedure=(
            "Track consumer_latency_p99_ms__max via read-only Q_CONSUMER_LAT after operator applies change.",
            "Verify broker_pending_count__mean decreases without causing processor latency spikes.",
            "Confirm consumer error rate remains within normal baseline.",
        ),
        acceptance_criteria=(
            "consumer_latency_p99_ms__max decreases significantly toward normal baseline.",
            "broker_pending_count__mean does not regress beyond +3.0.",
            "unhealthy_service_count__mean == 0.",
        ),
        monitoring_requirements=(
            "consumer.latency_p99_ms & error_rate",
            "broker.pending_count (Q_BROKER_QUEUE)",
            "processor.latency_p99_ms (Q_PROCESSOR_LAT)",
            "telemetry /services/health",
        ),
        rollback_triggers=(
            "consumer_error_rate or validator_error_rate increases by > +0.03.",
            "processor_latency_p99_ms__max exceeds safe envelope (+50.0 ms).",
            "Any service becomes unhealthy.",
        ),
        rollback_procedure=(
            "Restore previous consumer interval/concurrency setting (manual operator action).",
            "Confirm error rates and downstream processor latency stabilize.",
            "Trigger fresh read-only diagnostic snapshot before next proposal.",
        ),
    ),
    "schema_corruption": GroundedPlaybook(
        affected_services=("producer", "schema_validator", "broker"),
        risks=(
            "Target discrepancy: fault_injector emits corrupted events from 'producer', while Phase 8 "
            "INT_RESTORE_SCHEMA_CONFIG targets 'schema_validator'. Restoring validator config alone may not "
            "stop corrupted producer payloads.",
            "Relaxing schema checks to suppress errors would risk admitting malformed shipment records — DO NOT disable validation.",
        ),
        side_effects=(
            "Valid event flow into processor resumes once payload schema matches approved contract.",
        ),
        blast_radius=(
            "producer (event payload emission — actual Phase 2 fault target)",
            "schema_validator (contract enforcement — Phase 8 catalogue target)",
            "broker dead-letter queue (DLQ growth reduction)",
            "processor (restored valid shipment throughput)",
        ),
        preconditions=(
            "Verify approved shipment event schema version against both producer output and schema_validator rules.",
            "Confirm dead-lettered messages are preserved for manual inspection (no destructive purge).",
            "Snapshot current producer schema configuration and schema_validator ruleset.",
        ),
        validation_procedure=(
            "Confirm BOTH producer event payload conformance and schema_validator contract version.",
            "Monitor validator_error_rate__mean (Q_VALIDATOR_ERR) and broker_dead_letter_rate (Q_BROKER_DLQ).",
            "Verify downstream processor accepts restored valid events with zero error spikes.",
        ),
        acceptance_criteria=(
            "validator_error_rate__mean drops to normal envelope (<= +0.03 above normal).",
            "broker_dead_letter_rate stops growing.",
            "Schema compatibility confirmed on both producer and schema_validator sides.",
        ),
        monitoring_requirements=(
            "schema_validator.error_rate (Q_VALIDATOR_ERR)",
            "broker.dead_letter_count (Q_BROKER_DLQ)",
            "processor.throughput_rps & error_rate",
            "producer payload schema contract checks",
        ),
        rollback_triggers=(
            "Unexpected valid shipment rejections or validator error rate rise > +0.03.",
            "Malformed events detected in downstream processor persistence.",
            "Any service transitions out of UP health status.",
        ),
        rollback_procedure=(
            "Restore saved producer schema settings and schema_validator configuration (manual operator action).",
            "Keep strict schema validation enabled; quarantine suspect payloads to dead-letter queue.",
            "Escalate schema contract mismatch to engineering review before retrying.",
        ),
        discrepancy_note=SCHEMA_CORRUPTION_DISCREPANCY_NOTE,
    ),
    "processor_slowdown": GroundedPlaybook(
        affected_services=("processor", "consumer"),
        risks=(
            "Capacity restoration changes may shift contention onto local SQLite WAL / operational DB writes.",
            "Gaussian twin estimates do not model lock contention spikes directly.",
        ),
        side_effects=(
            "Downstream processing latency decreases and consumer-to-processor ratio stabilizes.",
        ),
        blast_radius=(
            "processor (primary execution service & operational DB writer)",
            "consumer (upstream caller waiting on processor response)",
        ),
        preconditions=(
            "Verify disk headroom and SQLite operational DB health via read-only checks.",
            "Snapshot current processor capacity/concurrency configuration.",
            "Confirm Phase 5 singleton diagnosis and Phase 8 SAFE_IN_SIMULATION report.",
        ),
        validation_procedure=(
            "Monitor processor_latency_p99_ms__max via Q_PROCESSOR_LAT and Q_PROCESSOR_DB_RO.",
            "Confirm consumer_latency_p99_ms__max does not regress during recovery.",
            "Verify processor error_rate remains stable at baseline.",
        ),
        acceptance_criteria=(
            "processor_latency_p99_ms__max improves significantly toward normal operating envelope.",
            "No increase in processor or consumer error rates (> +0.03).",
            "unhealthy_service_count__mean == 0.",
        ),
        monitoring_requirements=(
            "processor.latency_p99_ms (Q_PROCESSOR_LAT)",
            "processor_db average latency (Q_PROCESSOR_DB_RO)",
            "consumer.latency_p99_ms (Q_CONSUMER_LAT)",
            "telemetry /services/health",
        ),
        rollback_triggers=(
            "processor error_rate increases by > +0.03 or DB lock errors appear.",
            "processor or consumer p99 latency exceeds safe envelope (+50.0 ms).",
            "Any service becomes unhealthy.",
        ),
        rollback_procedure=(
            "Restore previous processor configuration (manual operator action).",
            "Confirm operational DB integrity via read-only check before further change.",
            "Re-run Phase 4–8 diagnostic workflow if degradation persists.",
        ),
    ),
}


def resolve_eligible_intervention_id(hypothesis_id: Optional[str]) -> Optional[str]:
    """Return the single deterministic eligible Phase 8 intervention ID, or None if unsupported."""
    if not hypothesis_id:
        return None
    int_id = ELIGIBLE_INTERVENTION_BY_HYPOTHESIS.get(hypothesis_id)
    if int_id is None or int_id in EXCLUDED_INTERVENTIONS:
        return None
    defn = INTERVENTION_BY_ID.get(int_id)
    if defn is None or not defn.simulation_supported:
        return None
    if hypothesis_id not in defn.supported_hypotheses:
        return None
    return int_id


def is_intervention_eligible_for_hypothesis(
    hypothesis_id: Optional[str],
    intervention_id: Optional[str],
) -> Tuple[bool, Optional[str]]:
    """Validate whether intervention_id is explicitly permitted for hypothesis_id."""
    if not hypothesis_id or hypothesis_id == "NORMAL" or hypothesis_id.startswith("UNKNOWN::"):
        return False, f"Hypothesis {hypothesis_id!r} is not eligible for corrective remediation."
    if not intervention_id:
        return False, "Missing intervention_id."
    if intervention_id in EXCLUDED_INTERVENTIONS:
        return False, f"Intervention {intervention_id!r} is excluded: {EXCLUDED_INTERVENTIONS[intervention_id]}"
    expected = resolve_eligible_intervention_id(hypothesis_id)
    if expected is None:
        return False, f"No eligible catalogue intervention maps to hypothesis {hypothesis_id!r}."
    if intervention_id != expected:
        return (
            False,
            f"Intervention {intervention_id!r} does not match the deterministic eligible mapping "
            f"{expected!r} for hypothesis {hypothesis_id!r}.",
        )
    return True, None


def _decompose_hypothesis(hypothesis_id: str) -> List[str]:
    if hypothesis_id in _SINGLE_PLAYBOOKS:
        return [hypothesis_id]
    for a, b in PAIR_FAULTS:
        if pair_hypothesis_id(a, b) == hypothesis_id:
            return [a, b]
    return []


def build_playbook_for_hypothesis(hypothesis_id: str) -> Optional[GroundedPlaybook]:
    """Compose a grounded single- or pair-fault playbook strictly from component playbooks."""
    parts = _decompose_hypothesis(hypothesis_id)
    if not parts:
        return None
    if len(parts) == 1:
        return _SINGLE_PLAYBOOKS[parts[0]]

    pb1, pb2 = _SINGLE_PLAYBOOKS[parts[0]], _SINGLE_PLAYBOOKS[parts[1]]

    def _dedupe(items: Tuple[str, ...] | List[str]) -> Tuple[str, ...]:
        return tuple(dict.fromkeys(items))

    discrepancy_notes = [n for n in (pb1.discrepancy_note, pb2.discrepancy_note) if n]
    coord_risk = (
        f"Coordinated pair-fault fix ({parts[0]} + {parts[1]}) carries higher coordination cost "
        "and interaction uncertainty; staged human-supervised execution is advised."
    )
    return GroundedPlaybook(
        affected_services=_dedupe(pb1.affected_services + pb2.affected_services),
        risks=_dedupe((coord_risk,) + pb1.risks + pb2.risks),
        side_effects=_dedupe(pb1.side_effects + pb2.side_effects),
        blast_radius=_dedupe(pb1.blast_radius + pb2.blast_radius),
        preconditions=_dedupe(pb1.preconditions + pb2.preconditions),
        validation_procedure=_dedupe(pb1.validation_procedure + pb2.validation_procedure),
        acceptance_criteria=_dedupe(pb1.acceptance_criteria + pb2.acceptance_criteria),
        monitoring_requirements=_dedupe(pb1.monitoring_requirements + pb2.monitoring_requirements),
        rollback_triggers=_dedupe(pb1.rollback_triggers + pb2.rollback_triggers),
        rollback_procedure=_dedupe(pb1.rollback_procedure + pb2.rollback_procedure),
        discrepancy_note=" | ".join(discrepancy_notes) if discrepancy_notes else None,
    )


def build_recommended_intervention(
    hypothesis_id: str,
    intervention_id: str,
    parameters: Optional[Dict[str, float]] = None,
) -> RecommendedIntervention:
    defn: InterventionDefinition = INTERVENTION_BY_ID[intervention_id]
    pb = build_playbook_for_hypothesis(hypothesis_id)
    merged_params = dict(defn.default_parameters)
    if parameters:
        merged_params.update(parameters)
    return RecommendedIntervention(
        intervention_id=defn.intervention_id,
        target_component=defn.target_component,
        affected_operational_services=list(pb.affected_services) if pb else [],
        description=defn.description,
        parameters=merged_params,
        expected_effects=dict(defn.expected_effects),
        resource_cost=defn.resource_cost,
        catalogue_discrepancy_note=pb.discrepancy_note if pb else None,
    )


def get_catalogue_mapping_snapshot() -> Dict[str, object]:
    """Return full transparency snapshot of eligible mappings, exclusions, and discrepancies."""
    entries = []
    for item in INTERVENTION_CATALOGUE:
        entries.append(
            {
                "intervention_id": item.intervention_id,
                "target_component": item.target_component,
                "supported_hypotheses": list(item.supported_hypotheses),
                "description": item.description,
                "default_parameters": dict(item.default_parameters),
                "parameter_bounds": {k: list(v) for k, v in item.parameter_bounds.items()},
                "resource_cost": item.resource_cost,
                "eligible_for_level02": item.intervention_id not in EXCLUDED_INTERVENTIONS,
                "exclusion_reason": EXCLUDED_INTERVENTIONS.get(item.intervention_id),
            }
        )
    assert set(ELIGIBLE_INTERVENTION_BY_HYPOTHESIS.keys()) == set(ALL_FAULT_HYPOTHESES)
    return {
        "eligible_mappings": dict(ELIGIBLE_INTERVENTION_BY_HYPOTHESIS),
        "excluded_interventions": dict(EXCLUDED_INTERVENTIONS),
        "discrepancies": list(KNOWN_DISCREPANCIES),
        "all_catalogue_entries": entries,
    }
