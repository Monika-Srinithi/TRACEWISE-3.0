"""Round 2 test suite: Remediation Tournament, Rollback Readiness, and Assurance Passport."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Dict

from fastapi.testclient import TestClient

from tracewise.remediation.assurance_passport import compute_passport_hash, verify_passport_integrity
from tracewise.remediation.config import RemediationConfig
from tracewise.remediation.inference_service import create_app
from tracewise.remediation.rollback_simulator import evaluate_rollback_readiness
from tracewise.remediation.schemas import ApprovalPackage
from tracewise.remediation.tournament import run_remediation_tournament


def _eligible_pkg_body(data_source: str = "EVALUATION_FIXTURE") -> Dict[str, Any]:
    return {
        "experiment_id": "EXP_ARENA_01",
        "workflow_id": "WF_ARENA_01",
        "data_source": data_source,
        "diagnosis_status": "ACCEPTED_KNOWN_DIAGNOSIS",
        "accepted_hypothesis": "broker_backlog",
        "leading_hypothesis": "broker_backlog",
        "bayesian_posterior": 0.99,
        "conformal_prediction_set": ["broker_backlog"],
        "evidence_gate_decision": "VERIFIED_DIAGNOSIS",
        "evidence_records": [
            {
                "evidence_id": "EVD_ARENA_01",
                "investigation_id": "EXP_ARENA_01",
                "query_id": "Q_BROKER_QUEUE",
                "source_service": "broker",
                "source_id": "replay://broker/EXP_ARENA_01",
                "value": 9.0,
            }
        ],
        "evidence_report": {
            "id_validation": {"all_valid": True},
            "provenance_validation": {"all_verified": True},
            "integrity_validation": {"valid": True},
            "manifest": {"manifest_hash": "ab" * 32},
        },
        "rehearsal_report": {
            "experiment_id": "cfexp_arena_01",
            "simulation_version": "cf-sim-v1.0",
            "seed": 8801,
            "intervention_id": "INT_INCREASE_BROKER_DRAIN",
            "decision": "REHEARSAL_APPROVED",
            "decision_rationale": "Approved in isolated twin.",
            "manifest_verified": True,
            "evidence_manifest_hash": "ab" * 32,
            "verified_evidence_ids": ["EVD_ARENA_01"],
            "counterfactual_result": {
                "baseline_outcome": {"n_repetitions": 10},
                "safety_assessment": {"verdict": "SAFE_IN_SIMULATION", "hard_violations": [], "warnings": []},
                "metric_comparisons": [],
            },
        },
        "measured_samples": [{"broker_pending_count": 9.0}],
        "llm_model_used": "qwen2.5:3b",
        "llm_incident_narrative": "Initial narrative",
    }


def test_tournament_matched_seeds_safety_veto_and_pareto() -> None:
    t1 = run_remediation_tournament(scenario_hypothesis="broker_backlog", seed=8801, n_repetitions=10)
    t2 = run_remediation_tournament(scenario_hypothesis="broker_backlog", seed=8801, n_repetitions=10)
    assert t1.model_dump() == t2.model_dump()
    assert t1.seeds == list(range(8801, 8811))
    assert t1.status == "RECOMMENDATION_SELECTED"
    assert t1.selected_intervention_id == "INT_INCREASE_BROKER_DRAIN"

    by_id = {c.candidate_key: c for c in t1.candidates}
    # Same baseline metrics shared across ALL candidates (identical matched seeds)
    baselines = [c.baseline_metrics for c in t1.candidates]
    assert all(b == baselines[0] for b in baselines)

    # Hard safety veto on aggressive broker flush
    flush = by_id["INT_AGGRESSIVE_BROKER_FLUSH@1.0"]
    assert flush.vetoed_by_safety is True
    assert flush.eligible is False
    assert flush.pareto_optimal is False
    assert len(flush.hard_violations) >= 1

    # Negative control rejected for zero efficacy
    noop = by_id["INT_NEGATIVE_CONTROL_NOOP@0.0"]
    assert noop.eligible is False
    assert noop.rehearsal_decision == "REHEARSAL_REJECTED"


def test_tournament_no_recommendation_when_ineligible_or_all_unsafe() -> None:
    # Blocked by Phase 5 ambiguity
    amb = run_remediation_tournament(
        scenario_hypothesis="broker_backlog",
        diagnosis_status="AMBIGUOUS_DIAGNOSIS",
    )
    assert amb.status == "NO_RECOMMENDATION"
    assert amb.selected_intervention_id is None

    # All candidates unsafe / noop
    all_bad = run_remediation_tournament(
        scenario_hypothesis="broker_backlog",
        candidate_specs=[
            ("INT_AGGRESSIVE_BROKER_FLUSH", {"restore_fraction": 1.0, "downstream_latency_spike_ms": 140.0}),
            ("INT_NEGATIVE_CONTROL_NOOP", {"restore_fraction": 0.0}),
        ],
    )
    assert all_bad.status == "NO_RECOMMENDATION"
    assert all(not c.eligible for c in all_bad.candidates)

    # Insufficient repetitions -> inconclusive -> NO_RECOMMENDATION
    inconc = run_remediation_tournament(scenario_hypothesis="broker_backlog", n_repetitions=2)
    assert inconc.status == "NO_RECOMMENDATION"


def test_tournament_pair_fault_compares_multi_and_partial_fixes() -> None:
    res = run_remediation_tournament(
        scenario_hypothesis="PAIR::consumer_slowdown+schema_corruption",
        seed=8801,
        n_repetitions=10,
    )
    assert res.status == "RECOMMENDATION_SELECTED"
    ids = {c.intervention_id for c in res.candidates}
    assert {"INT_MULTI_COMPONENT_FIX", "INT_RESTORE_CONSUMER_INTERVAL", "INT_RESTORE_SCHEMA_CONFIG", "INT_NEGATIVE_CONTROL_NOOP"}.issubset(ids)
    assert len(res.pareto_frontier_keys) >= 1


def test_rollback_verified_failed_unverified_and_plan_only() -> None:
    ok = evaluate_rollback_readiness(
        scenario_hypothesis="broker_backlog",
        intervention_id="INT_INCREASE_BROKER_DRAIN",
        parameters={"restore_fraction": 1.0},
        seed=8801,
        n_repetitions=10,
    )
    assert ok.status == "ROLLBACK_VERIFIED_IN_SIMULATION"
    assert ok.failure_reasons == []
    assert "NOT production rollback validation" in ok.simulation_disclaimer

    # Aggressive flush / residual spike fails rollback safety envelope
    fail = evaluate_rollback_readiness(
        scenario_hypothesis="broker_backlog",
        intervention_id="INT_AGGRESSIVE_BROKER_FLUSH",
        parameters={"restore_fraction": 1.0, "downstream_latency_spike_ms": 140.0},
        seed=8801,
        n_repetitions=10,
    )
    assert fail.status == "ROLLBACK_FAILED"
    assert len(fail.failure_reasons) >= 1

    fail_spike = evaluate_rollback_readiness(
        scenario_hypothesis="broker_backlog",
        intervention_id="INT_INCREASE_BROKER_DRAIN",
        parameters={"restore_fraction": 1.0},
        residual_spike_ms=85.0,
    )
    assert fail_spike.status == "ROLLBACK_FAILED"

    unv = evaluate_rollback_readiness(
        scenario_hypothesis="broker_backlog",
        intervention_id="INT_INCREASE_BROKER_DRAIN",
        n_repetitions=2,
    )
    assert unv.status == "ROLLBACK_UNVERIFIED"

    plan = evaluate_rollback_readiness(scenario_hypothesis="UNKNOWN::x", intervention_id=None)
    assert plan.status == "PLAN_ONLY"


def test_passport_hash_llm_exclusion_approval_invalidation_and_stale_conflict(tmp_path: Path) -> None:
    db_path = tmp_path / "approval_packages.db"
    client = TestClient(create_app(RemediationConfig(db_path=db_path)))

    # Create eligible package (fixture source cleanly labeled)
    pkg = client.post("/remediation/packages/generate", json=_eligible_pkg_body("EVALUATION_FIXTURE")).json()
    pid = pkg["package_id"]
    orig_hash = pkg["passport_hash"]
    assert orig_hash and len(orig_hash) == 64
    assert pkg["tournament_summary"]["status"] == "RECOMMENDATION_SELECTED"
    assert pkg["rollback_readiness"]["status"] == "ROLLBACK_VERIFIED_IN_SIMULATION"
    assert pkg["measured_telemetry"]["source_label"] == "EVALUATION_FIXTURE"

    # LLM narrative alone does NOT change canonical passport hash
    pkg_obj = ApprovalPackage.model_validate(pkg)
    pkg_copy = pkg_obj.model_copy(deep=True)
    pkg_copy.llm_narrative.incident_narrative = "Different non-authoritative wording"
    assert compute_passport_hash(pkg_copy) == orig_hash

    # Verify passport OK initially
    v0 = client.get(f"/remediation/packages/{pid}/verify-passport").json()
    assert v0["valid_integrity"] is True
    assert v0["approval_binding_valid"] is True

    # Approve bound to exact passport hash
    approved = client.post(
        f"/remediation/packages/{pid}/decision",
        json={
            "approver_id": "sre-alice",
            "decision": "APPROVE",
            "rationale": "Bound approval test.",
            "expected_passport_hash": orig_hash,
        },
    ).json()
    assert approved["approval_status"] == "APPROVED_NOT_EXECUTED"
    assert approved["bound_passport_hash"] == orig_hash
    assert approved["execution_status"] == "NOT_EXECUTED"

    # Modify package technical field -> hash changes & prior approval MUST be invalidated!
    modified = client.post(
        f"/remediation/packages/{pid}/modify",
        json={
            "actor": "editor-bob",
            "reason": "Added downstream contention risk note.",
            "risks": [*approved["risks"], "Additional peak-hour contention risk."],
        },
    ).json()
    assert modified["passport_hash"] != orig_hash
    assert modified["approval_invalidated"] is True
    assert modified["approval_status"] == "PENDING_HUMAN_APPROVAL"
    assert modified["human_approver"] is None
    assert modified["execution_status"] == "NOT_EXECUTED"

    # Stale expected hash MUST return HTTP 409 Conflict
    stale_res = client.post(
        f"/remediation/packages/{pid}/decision",
        json={
            "approver_id": "sre-alice",
            "decision": "APPROVE",
            "expected_passport_hash": orig_hash,
        },
    )
    assert stale_res.status_code == 409

    # Audit log records invalidation permanently
    aud = client.get(f"/remediation/packages/{pid}/audit").json()
    assert "APPROVAL_INVALIDATED_PACKAGE_MODIFIED" in [a["event_type"] for a in aud]
    assert all(a["execution_status"] == "NOT_EXECUTED" for a in aud)

    # Fresh approval against new hash succeeds and stays NOT_EXECUTED
    reapproved = client.post(
        f"/remediation/packages/{pid}/decision",
        json={
            "approver_id": "sre-alice",
            "decision": "APPROVE",
            "expected_passport_hash": modified["passport_hash"],
        },
    ).json()
    assert reapproved["approval_status"] == "APPROVED_NOT_EXECUTED"
    assert reapproved["bound_passport_hash"] == modified["passport_hash"]
    assert reapproved["execution_status"] == "NOT_EXECUTED"

    # Direct SQLite tampering of payload breaks /verify-passport
    with sqlite3.connect(str(db_path)) as conn:
        row = conn.execute("SELECT payload_json FROM approval_packages WHERE package_id = ?", (pid,)).fetchone()
        tampered = json.loads(row[0])
        tampered["risks"] = ["tampered directly in sqlite"]
        conn.execute("UPDATE approval_packages SET payload_json = ? WHERE package_id = ?", (json.dumps(tampered), pid))

    vt = client.get(f"/remediation/packages/{pid}/verify-passport").json()
    assert vt["valid_integrity"] is False
    assert vt["approval_binding_valid"] is False
    assert vt["requires_fresh_review"] is True


def test_arena_api_routes_and_live_fixture_label_separation(tmp_path: Path) -> None:
    client = TestClient(create_app(RemediationConfig(db_path=tmp_path / "arena.db")))
    t = client.post("/remediation/tournament/run", json={"scenario_hypothesis": "broker_backlog", "seed": 8801, "n_repetitions": 10})
    assert t.status_code == 200
    assert t.json()["status"] == "RECOMMENDATION_SELECTED"

    rb = client.post("/remediation/rollback/simulate", json={"scenario_hypothesis": "broker_backlog", "intervention_id": "INT_INCREASE_BROKER_DRAIN"})
    assert rb.status_code == 200
    assert rb.json()["status"] == "ROLLBACK_VERIFIED_IN_SIMULATION"

    live_pkg = client.post("/remediation/packages/generate", json=_eligible_pkg_body("MEASURED_LIVE_TELEMETRY")).json()
    fix_pkg = client.post("/remediation/packages/generate", json=_eligible_pkg_body("EVALUATION_FIXTURE")).json()
    assert live_pkg["measured_telemetry"]["source_label"] == "MEASURED_LIVE_TELEMETRY"
    assert fix_pkg["measured_telemetry"]["source_label"] == "EVALUATION_FIXTURE"
    assert live_pkg["execution_status"] == "NOT_EXECUTED"
    assert fix_pkg["execution_status"] == "NOT_EXECUTED"
