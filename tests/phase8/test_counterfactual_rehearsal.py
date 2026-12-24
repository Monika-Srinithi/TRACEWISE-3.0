"""Phase 8 Counterfactual Fix Rehearsal unit, isolation, safety, and API tests."""

from __future__ import annotations

import ast
from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient

from tracewise.counterfactual.config import CounterfactualConfig, DEFAULT_CONFIG
from tracewise.counterfactual.inference_service import create_counterfactual_app
from tracewise.counterfactual.intervention_catalogue import INTERVENTION_BY_ID, INTERVENTION_CATALOGUE
from tracewise.counterfactual.rehearsal_controller import RehearsalController
from tracewise.counterfactual.schemas import InterventionDecision, RehearsalRequest, SafetyVerdict
from tracewise.counterfactual.simulation_state import clone_state_for_intervention, create_initial_state
from tracewise.evidence_verification.hash_commitment import build_manifest
from tracewise.evidence_verification.schemas import EvidenceRecord
from tracewise.twin.config import SINGLE_FAULTS, pair_hypothesis_id


def _make_manifest_bundle(investigation_id: str = "inv_test_001"):
    now = datetime.now(timezone.utc).isoformat()
    records = [
        EvidenceRecord(
            evidence_id=f"ev_{investigation_id}_01",
            investigation_id=investigation_id,
            query_id="Q_BROKER_PENDING",
            source_service="broker",
            source_id="broker-01",
            metric_name="broker_pending_count",
            target_feature_name="broker_pending_count__mean",
            value=10.0,
            observation_timestamp=now,
            overlap_group="broker_queue",
        )
    ]
    manifest = build_manifest(investigation_id=investigation_id, records=records)
    return records, manifest


def test_isolation_no_live_platform_or_fault_injector_imports() -> None:
    """Counterfactual modules must never import fault_injector or live platform service modules."""
    cf_dir = Path("tracewise/counterfactual")
    forbidden = ("fault_injector", "ground_truth", "logistics_platform.services", "httpx", "requests")
    for py_file in cf_dir.glob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    for bad in forbidden:
                        assert bad not in alias.name, f"{py_file} imports forbidden module {alias.name}"
            elif isinstance(node, ast.ImportFrom) and node.module:
                for bad in forbidden:
                    assert bad not in node.module, f"{py_file} imports from forbidden module {node.module}"


def test_catalogue_completeness_and_bounds() -> None:
    assert len(INTERVENTION_CATALOGUE) >= 8
    for item in INTERVENTION_CATALOGUE:
        assert item.intervention_id in INTERVENTION_BY_ID
        for param, bounds in item.parameter_bounds.items():
            assert len(bounds) == 2
            assert bounds[0] <= bounds[1]
            if param in item.default_parameters:
                val = item.default_parameters[param]
                assert bounds[0] <= val <= bounds[1]


def test_baseline_state_immutability_on_clone() -> None:
    base = create_initial_state("broker_backlog")
    cf = clone_state_for_intervention(base, "INT_INCREASE_BROKER_DRAIN", {"restore_fraction": 0.8})
    assert base.is_baseline is True
    assert base.applied_intervention_id is None
    assert base.intervention_parameters == {}
    assert cf.is_baseline is False
    assert cf.applied_intervention_id == "INT_INCREASE_BROKER_DRAIN"
    assert cf.intervention_parameters == {"restore_fraction": 0.8}


def test_matched_seed_determinism() -> None:
    controller = RehearsalController()
    records, manifest = _make_manifest_bundle("inv_det")
    req = RehearsalRequest(
        investigation_id="inv_det",
        diagnosed_hypothesis="producer_slowdown",
        diagnosis_status="ACCEPTED_KNOWN_DIAGNOSIS",
        evidence_gate_decision="VERIFIED_DIAGNOSIS",
        evidence_records=records,
        manifest=manifest,
        intervention_id="INT_RESTORE_PRODUCER_RATE",
        seed=8421,
        n_repetitions=8,
    )
    rep1 = controller.rehearse(req)
    rep2 = controller.rehearse(req)
    assert rep1.decision == rep2.decision == InterventionDecision.REHEARSAL_APPROVED
    assert rep1.counterfactual_result is not None and rep2.counterfactual_result is not None
    assert rep1.counterfactual_result.baseline_outcome.mean_metrics == rep2.counterfactual_result.baseline_outcome.mean_metrics
    assert rep1.counterfactual_result.intervention_outcome.mean_metrics == rep2.counterfactual_result.intervention_outcome.mean_metrics


def test_all_single_faults_approved_with_matching_intervention() -> None:
    mapping = {
        "producer_slowdown": "INT_RESTORE_PRODUCER_RATE",
        "broker_backlog": "INT_INCREASE_BROKER_DRAIN",
        "consumer_slowdown": "INT_RESTORE_CONSUMER_INTERVAL",
        "schema_corruption": "INT_RESTORE_SCHEMA_CONFIG",
        "processor_slowdown": "INT_RESTORE_PROCESSOR_CAPACITY",
    }
    controller = RehearsalController()
    for idx, fault in enumerate(SINGLE_FAULTS):
        records, manifest = _make_manifest_bundle(f"inv_sf_{idx}")
        rep = controller.rehearse(
            RehearsalRequest(
                investigation_id=f"inv_sf_{idx}",
                diagnosed_hypothesis=fault,
                diagnosis_status="ACCEPTED_KNOWN_DIAGNOSIS",
                evidence_gate_decision="VERIFIED_DIAGNOSIS",
                evidence_records=records,
                manifest=manifest,
                intervention_id=mapping[fault],
                seed=8200 + idx,
                n_repetitions=10,
            )
        )
        assert rep.decision == InterventionDecision.REHEARSAL_APPROVED, f"{fault}: {rep.decision_rationale}"
        assert "does NOT authorize" in rep.simulation_disclaimer and "simulated" in rep.simulation_disclaimer.lower()


def test_pair_fault_multi_fix_approved() -> None:
    controller = RehearsalController()
    records, manifest = _make_manifest_bundle("inv_pair")
    pair_id = pair_hypothesis_id("broker_backlog", "processor_slowdown")
    rep = controller.rehearse(
        RehearsalRequest(
            investigation_id="inv_pair",
            diagnosed_hypothesis=pair_id,
            diagnosis_status="ACCEPTED_KNOWN_DIAGNOSIS",
            evidence_gate_decision="VERIFIED_DIAGNOSIS",
            evidence_records=records,
            manifest=manifest,
            intervention_id="INT_MULTI_COMPONENT_FIX",
            seed=8300,
            n_repetitions=10,
        )
    )
    assert rep.decision == InterventionDecision.REHEARSAL_APPROVED


def test_negative_control_noop_rejected() -> None:
    controller = RehearsalController()
    records, manifest = _make_manifest_bundle("inv_noop")
    rep = controller.rehearse(
        RehearsalRequest(
            investigation_id="inv_noop",
            diagnosed_hypothesis="consumer_slowdown",
            diagnosis_status="ACCEPTED_KNOWN_DIAGNOSIS",
            evidence_gate_decision="VERIFIED_DIAGNOSIS",
            evidence_records=records,
            manifest=manifest,
            intervention_id="INT_NEGATIVE_CONTROL_NOOP",
            seed=8400,
            n_repetitions=10,
        )
    )
    assert rep.decision == InterventionDecision.REHEARSAL_REJECTED


def test_wrong_target_intervention_rejected() -> None:
    controller = RehearsalController()
    records, manifest = _make_manifest_bundle("inv_wrong")
    rep = controller.rehearse(
        RehearsalRequest(
            investigation_id="inv_wrong",
            diagnosed_hypothesis="producer_slowdown",
            diagnosis_status="ACCEPTED_KNOWN_DIAGNOSIS",
            evidence_gate_decision="VERIFIED_DIAGNOSIS",
            evidence_records=records,
            manifest=manifest,
            intervention_id="INT_RESTORE_SCHEMA_CONFIG",
            seed=8500,
            n_repetitions=10,
        ),
        allow_wrong_target_for_eval=True,
    )
    assert rep.decision == InterventionDecision.REHEARSAL_REJECTED


def test_unsafe_side_effect_blocked() -> None:
    controller = RehearsalController()
    records, manifest = _make_manifest_bundle("inv_unsafe")
    rep = controller.rehearse(
        RehearsalRequest(
            investigation_id="inv_unsafe",
            diagnosed_hypothesis="broker_backlog",
            diagnosis_status="ACCEPTED_KNOWN_DIAGNOSIS",
            evidence_gate_decision="VERIFIED_DIAGNOSIS",
            evidence_records=records,
            manifest=manifest,
            intervention_id="INT_AGGRESSIVE_BROKER_FLUSH",
            intervention_parameters={"restore_fraction": 1.0, "downstream_latency_spike_ms": 150.0},
            seed=8600,
            n_repetitions=10,
        )
    )
    assert rep.decision == InterventionDecision.UNSAFE_INTERVENTION
    assert rep.counterfactual_result is not None
    assert rep.counterfactual_result.safety_assessment.verdict == SafetyVerdict.UNSAFE_IN_SIMULATION
    assert len(rep.counterfactual_result.safety_assessment.hard_violations) >= 1


def test_unknown_and_ambiguous_diagnoses_unsupported() -> None:
    controller = RehearsalController()
    records, manifest = _make_manifest_bundle("inv_unk")
    rep_unk = controller.rehearse(
        RehearsalRequest(
            investigation_id="inv_unk",
            diagnosed_hypothesis="UNKNOWN::triple_fault",
            diagnosis_status="UNKNOWN_OR_OUT_OF_MODEL",
            evidence_gate_decision="UNKNOWN_OR_OUT_OF_MODEL",
            evidence_records=records,
            manifest=manifest,
            intervention_id="INT_RESTORE_PRODUCER_RATE",
        )
    )
    assert rep_unk.decision == InterventionDecision.UNSUPPORTED_DIAGNOSIS
    assert rep_unk.counterfactual_result is None


def test_invalid_parameter_bounds_rejected() -> None:
    controller = RehearsalController()
    records, manifest = _make_manifest_bundle("inv_oob")
    rep = controller.rehearse(
        RehearsalRequest(
            investigation_id="inv_oob",
            diagnosed_hypothesis="producer_slowdown",
            diagnosis_status="ACCEPTED_KNOWN_DIAGNOSIS",
            evidence_gate_decision="VERIFIED_DIAGNOSIS",
            evidence_records=records,
            manifest=manifest,
            intervention_id="INT_RESTORE_PRODUCER_RATE",
            intervention_parameters={"restore_fraction": 3.0},
        )
    )
    assert rep.decision == InterventionDecision.INVALID_INTERVENTION


def test_tampered_manifest_rejected() -> None:
    controller = RehearsalController()
    records, manifest = _make_manifest_bundle("inv_tamper")
    manifest.manifest_hash = "f" * 64
    rep = controller.rehearse(
        RehearsalRequest(
            investigation_id="inv_tamper",
            diagnosed_hypothesis="producer_slowdown",
            diagnosis_status="ACCEPTED_KNOWN_DIAGNOSIS",
            evidence_gate_decision="VERIFIED_DIAGNOSIS",
            evidence_records=records,
            manifest=manifest,
            intervention_id="INT_RESTORE_PRODUCER_RATE",
        )
    )
    assert rep.decision == InterventionDecision.INVALID_INTERVENTION
    assert rep.manifest_verified is False


def test_missing_manifest_rejected_when_required() -> None:
    controller = RehearsalController(config=DEFAULT_CONFIG)
    rep = controller.rehearse(
        RehearsalRequest(
            investigation_id="inv_nomf",
            diagnosed_hypothesis="producer_slowdown",
            diagnosis_status="ACCEPTED_KNOWN_DIAGNOSIS",
            evidence_gate_decision="VERIFIED_DIAGNOSIS",
            evidence_records=[],
            manifest=None,
            intervention_id="INT_RESTORE_PRODUCER_RATE",
        )
    )
    assert rep.decision == InterventionDecision.INVALID_INTERVENTION


def test_insufficient_repetitions_inconclusive() -> None:
    controller = RehearsalController(config=CounterfactualConfig(min_repetitions=3))
    records, manifest = _make_manifest_bundle("inv_lowrep")
    rep = controller.rehearse(
        RehearsalRequest(
            investigation_id="inv_lowrep",
            diagnosed_hypothesis="producer_slowdown",
            diagnosis_status="ACCEPTED_KNOWN_DIAGNOSIS",
            evidence_gate_decision="VERIFIED_DIAGNOSIS",
            evidence_records=records,
            manifest=manifest,
            intervention_id="INT_RESTORE_PRODUCER_RATE",
            n_repetitions=2,
        )
    )
    assert rep.decision == InterventionDecision.REHEARSAL_INCONCLUSIVE


def test_fastapi_counterfactual_endpoints() -> None:
    app = create_counterfactual_app()
    client = TestClient(app)

    assert client.get("/counterfactual/health").status_code == 200
    assert client.get("/counterfactual/model-info").json()["n_hypotheses"] == 16
    assert len(client.get("/counterfactual/interventions").json()) >= 8

    plan_resp = client.post(
        "/counterfactual/plan",
        json={"diagnosed_hypothesis": "broker_backlog", "include_negative_control": False},
    )
    assert plan_resp.status_code == 200
    ids = {item["intervention_id"] for item in plan_resp.json()}
    assert "INT_INCREASE_BROKER_DRAIN" in ids

    records, manifest = _make_manifest_bundle("inv_api")
    reh_resp = client.post(
        "/counterfactual/rehearse",
        json={
            "investigation_id": "inv_api",
            "diagnosed_hypothesis": "broker_backlog",
            "diagnosis_status": "ACCEPTED_KNOWN_DIAGNOSIS",
            "evidence_gate_decision": "VERIFIED_DIAGNOSIS",
            "evidence_records": [r.model_dump() for r in records],
            "manifest": manifest.model_dump(),
            "intervention_id": "INT_INCREASE_BROKER_DRAIN",
            "seed": 8888,
            "n_repetitions": 6,
        },
    )
    assert reh_resp.status_code == 200
    data = reh_resp.json()
    assert data["decision"] == "REHEARSAL_APPROVED"
    exp_id = data["experiment_id"]
    assert client.get(f"/counterfactual/report/{exp_id}").status_code == 200
    assert client.get(f"/counterfactual/result/{exp_id}").status_code == 200
    assert client.get("/counterfactual/status").json()["total_experiments"] == 1
