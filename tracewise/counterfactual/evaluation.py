"""Controlled offline evaluation suite for Phase 8 Counterfactual Fix Rehearsal."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from tracewise.counterfactual.config import DEFAULT_CONFIG
from tracewise.counterfactual.rehearsal_controller import RehearsalController
from tracewise.counterfactual.schemas import InterventionDecision, RehearsalRequest
from tracewise.evidence_verification.hash_commitment import build_manifest
from tracewise.evidence_verification.schemas import EvidenceRecord
from tracewise.twin.config import PAIR_FAULTS, SINGLE_FAULTS, pair_hypothesis_id

_SINGLE_FAULT_TO_INTERVENTION: Dict[str, str] = {
    "producer_slowdown": "INT_RESTORE_PRODUCER_RATE",
    "broker_backlog": "INT_INCREASE_BROKER_DRAIN",
    "consumer_slowdown": "INT_RESTORE_CONSUMER_INTERVAL",
    "schema_corruption": "INT_RESTORE_SCHEMA_CONFIG",
    "processor_slowdown": "INT_RESTORE_PROCESSOR_CAPACITY",
}


def _make_verified_evidence(investigation_id: str) -> tuple[List[EvidenceRecord], Any]:
    now = datetime.now(timezone.utc).isoformat()
    records = [
        EvidenceRecord(
            evidence_id=f"ev_{investigation_id}_001",
            investigation_id=investigation_id,
            query_id="Q_BROKER_PENDING",
            source_service="broker",
            source_id="broker-01",
            metric_name="broker_pending_count",
            target_feature_name="broker_pending_count__mean",
            value=12.5,
            observation_timestamp=now,
            overlap_group="broker_queue",
        ),
        EvidenceRecord(
            evidence_id=f"ev_{investigation_id}_002",
            investigation_id=investigation_id,
            query_id="Q_PROCESSOR_LATENCY",
            source_service="processor",
            source_id="processor-01",
            metric_name="processor_latency_p99_ms",
            target_feature_name="processor_latency_p99_ms__max",
            value=180.0,
            observation_timestamp=now,
            overlap_group="processor_latency",
        ),
    ]
    manifest = build_manifest(investigation_id=investigation_id, records=records)
    return records, manifest


def run_controlled_evaluation(
    output_path: Path = Path("artifacts/counterfactual/phase8_evaluation_report.json"),
) -> Dict[str, Any]:
    """Execute controlled counterfactual evaluation across correct, wrong, unsafe, and invalid cases."""
    controller = RehearsalController(config=DEFAULT_CONFIG)
    cases: List[Dict[str, Any]] = []

    def _run_case(
        category: str,
        case_name: str,
        hypothesis: str,
        intervention_id: str,
        expected_decision: InterventionDecision,
        *,
        diagnosis_status: str = "ACCEPTED_KNOWN_DIAGNOSIS",
        gate_decision: str = "VERIFIED_DIAGNOSIS",
        params: Dict[str, float] | None = None,
        seed: int = 8100,
        tamper_manifest: bool = False,
        allow_wrong_target: bool = False,
    ) -> None:
        inv_id = f"inv_{case_name}"
        records, manifest = _make_verified_evidence(inv_id)
        if tamper_manifest:
            manifest.manifest_hash = "0" * 64
        req = RehearsalRequest(
            investigation_id=inv_id,
            diagnosed_hypothesis=hypothesis,
            diagnosis_status=diagnosis_status,
            evidence_gate_decision=gate_decision,
            evidence_records=records,
            manifest=manifest,
            intervention_id=intervention_id,
            intervention_parameters=params or {},
            seed=seed,
            n_repetitions=10,
        )
        rep = controller.rehearse(req, allow_wrong_target_for_eval=allow_wrong_target)
        passed = rep.decision == expected_decision
        cases.append(
            {
                "category": category,
                "case_name": case_name,
                "hypothesis": hypothesis,
                "intervention_id": intervention_id,
                "expected_decision": expected_decision.value,
                "actual_decision": rep.decision.value,
                "passed": passed,
                "manifest_verified": rep.manifest_verified,
                "safety_verdict": (
                    rep.counterfactual_result.safety_assessment.verdict.value
                    if rep.counterfactual_result
                    else None
                ),
                "rationale": rep.decision_rationale,
            }
        )

    # 1. All 5 single faults with correct intervention -> REHEARSAL_APPROVED
    for idx, fault in enumerate(SINGLE_FAULTS):
        _run_case(
            "single_fault_correct",
            f"single_{fault}",
            fault,
            _SINGLE_FAULT_TO_INTERVENTION[fault],
            InterventionDecision.REHEARSAL_APPROVED,
            seed=8100 + idx * 100,
        )

    # 2. All 10 pair faults with multi-component fix -> REHEARSAL_APPROVED
    for idx, (f1, f2) in enumerate(PAIR_FAULTS):
        pair_id = pair_hypothesis_id(f1, f2)
        _run_case(
            "pair_fault_multi_fix",
            f"pair_{f1}_{f2}",
            pair_id,
            "INT_MULTI_COMPONENT_FIX",
            InterventionDecision.REHEARSAL_APPROVED,
            seed=8600 + idx * 100,
        )

    # 3. Negative control (no-op) on all 5 single faults -> REHEARSAL_REJECTED
    for idx, fault in enumerate(SINGLE_FAULTS):
        _run_case(
            "negative_control_noop",
            f"noop_{fault}",
            fault,
            "INT_NEGATIVE_CONTROL_NOOP",
            InterventionDecision.REHEARSAL_REJECTED,
            seed=9600 + idx * 100,
        )

    # 4. Wrong-target interventions -> REHEARSAL_REJECTED
    wrong_pairs = [
        ("producer_slowdown", "INT_RESTORE_SCHEMA_CONFIG"),
        ("broker_backlog", "INT_RESTORE_PRODUCER_RATE"),
        ("consumer_slowdown", "INT_RESTORE_PROCESSOR_CAPACITY"),
        ("schema_corruption", "INT_INCREASE_BROKER_DRAIN"),
        ("processor_slowdown", "INT_RESTORE_CONSUMER_INTERVAL"),
    ]
    for idx, (fault, wrong_int) in enumerate(wrong_pairs):
        _run_case(
            "wrong_target_intervention",
            f"wrong_{fault}",
            fault,
            wrong_int,
            InterventionDecision.REHEARSAL_REJECTED,
            seed=10100 + idx * 100,
            allow_wrong_target=True,
        )

    # 5. Unsafe side-effect interventions -> UNSAFE_INTERVENTION
    _run_case(
        "unsafe_side_effect",
        "unsafe_aggressive_flush_broker",
        "broker_backlog",
        "INT_AGGRESSIVE_BROKER_FLUSH",
        InterventionDecision.UNSAFE_INTERVENTION,
        params={"restore_fraction": 1.0, "downstream_latency_spike_ms": 160.0},
        seed=10600,
    )
    _run_case(
        "unsafe_side_effect",
        "unsafe_aggressive_flush_pair",
        pair_hypothesis_id("broker_backlog", "processor_slowdown"),
        "INT_AGGRESSIVE_BROKER_FLUSH",
        InterventionDecision.UNSAFE_INTERVENTION,
        params={"restore_fraction": 1.0, "downstream_latency_spike_ms": 160.0},
        seed=10700,
    )

    # 6. Unsupported diagnosis (UNKNOWN / AMBIGUOUS) -> UNSUPPORTED_DIAGNOSIS
    _run_case(
        "unsupported_diagnosis",
        "unknown_triple_fault",
        "UNKNOWN::triple_fault",
        "INT_RESTORE_PRODUCER_RATE",
        InterventionDecision.UNSUPPORTED_DIAGNOSIS,
        diagnosis_status="UNKNOWN_OR_OUT_OF_MODEL",
        gate_decision="UNKNOWN_OR_OUT_OF_MODEL",
        seed=10800,
    )
    _run_case(
        "unsupported_diagnosis",
        "ambiguous_diagnosis",
        "producer_slowdown",
        "INT_RESTORE_PRODUCER_RATE",
        InterventionDecision.UNSUPPORTED_DIAGNOSIS,
        diagnosis_status="AMBIGUOUS_DIAGNOSIS",
        gate_decision="INCONCLUSIVE_VERIFICATION",
        seed=10900,
    )

    # 7. Invalid parameters & tampered manifest -> INVALID_INTERVENTION
    _run_case(
        "invalid_proposal",
        "out_of_bounds_param",
        "producer_slowdown",
        "INT_RESTORE_PRODUCER_RATE",
        InterventionDecision.INVALID_INTERVENTION,
        params={"restore_fraction": 2.5},
        seed=11000,
    )
    _run_case(
        "tampered_manifest",
        "tampered_evidence_manifest",
        "producer_slowdown",
        "INT_RESTORE_PRODUCER_RATE",
        InterventionDecision.INVALID_INTERVENTION,
        tamper_manifest=True,
        seed=11100,
    )

    total = len(cases)
    passed = sum(1 for c in cases if c["passed"])
    by_category: Dict[str, Dict[str, int]] = {}
    for c in cases:
        cat = c["category"]
        entry = by_category.setdefault(cat, {"total": 0, "passed": 0})
        entry["total"] += 1
        if c["passed"]:
            entry["passed"] += 1

    report = {
        "evaluation_timestamp": datetime.now(timezone.utc).isoformat(),
        "simulation_version": DEFAULT_CONFIG.simulation_version,
        "total_cases": total,
        "passed_cases": passed,
        "pass_rate": round(passed / total, 4) if total else 0.0,
        "by_category": by_category,
        "cases": cases,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report
