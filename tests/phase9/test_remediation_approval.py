"""Comprehensive Level 02 / Phase 9 test suite: eligibility, safety invariants, audit immutability, API."""

from __future__ import annotations

import ast
import sqlite3
from pathlib import Path
from typing import Any, Dict

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from tracewise.remediation.catalogue_mapper import (
    EXCLUDED_INTERVENTIONS,
    SCHEMA_CORRUPTION_DISCREPANCY_NOTE,
    resolve_eligible_intervention_id,
)
from tracewise.remediation.config import RemediationConfig
from tracewise.remediation.inference_service import create_app
from tracewise.remediation.schemas import ApprovalPackage, ApprovalStatus
from tracewise.twin.config import ALL_FAULT_HYPOTHESES, PAIR_FAULTS, SINGLE_FAULTS, pair_hypothesis_id


def _eligible_payload(
    *,
    hypothesis: str = "broker_backlog",
    intervention_id: str = "INT_INCREASE_BROKER_DRAIN",
    diagnosis_status: str = "ACCEPTED_KNOWN_DIAGNOSIS",
    evidence_gate_decision: str = "VERIFIED_DIAGNOSIS",
    manifest_verified: bool = True,
    rehearsal_decision: str = "REHEARSAL_APPROVED",
    safety_verdict: str = "SAFE_IN_SIMULATION",
    id_all_valid: bool = True,
    provenance_all_verified: bool = True,
    integrity_valid: bool = True,
    extra: Dict[str, Any] | None = None,
) -> Dict[str, Any]:
    body: Dict[str, Any] = {
        "experiment_id": "EXP_TEST_L02_01",
        "workflow_id": "WF_TEST_L02_01",
        "data_source": "EVALUATION_FIXTURE",
        "diagnosis_status": diagnosis_status,
        "accepted_hypothesis": hypothesis if diagnosis_status == "ACCEPTED_KNOWN_DIAGNOSIS" else None,
        "leading_hypothesis": hypothesis,
        "bayesian_posterior": 0.9942,
        "conformal_prediction_set": [hypothesis],
        "evidence_gate_decision": evidence_gate_decision,
        "evidence_records": [
            {
                "evidence_id": "EVD_TEST_L02_01",
                "investigation_id": "EXP_TEST_L02_01",
                "query_id": "Q_BROKER_QUEUE",
                "source_service": "broker",
                "source_id": "http://127.0.0.1:8002/streams/shipment_events/metrics",
                "value": 9.0,
            }
        ],
        "evidence_report": {
            "id_validation": {"all_valid": id_all_valid},
            "provenance_validation": {"all_verified": provenance_all_verified},
            "integrity_validation": {"valid": integrity_valid},
            "manifest": {"manifest_hash": "abc123def456" * 5},
        },
        "rehearsal_report": {
            "experiment_id": "cfexp_test_01",
            "simulation_version": "cf-sim-v1.0",
            "seed": 8801,
            "intervention_id": intervention_id,
            "decision": rehearsal_decision,
            "decision_rationale": "Approved in isolated twin simulation.",
            "manifest_verified": manifest_verified,
            "evidence_manifest_hash": "abc123def456" * 5 if manifest_verified else None,
            "verified_evidence_ids": ["EVD_TEST_L02_01"] if manifest_verified else [],
            "counterfactual_result": {
                "baseline_outcome": {"n_repetitions": 10},
                "safety_assessment": {
                    "verdict": safety_verdict,
                    "hard_violations": [] if safety_verdict == "SAFE_IN_SIMULATION" else ["processor +87.4ms"],
                    "warnings": [],
                },
                "metric_comparisons": [
                    {
                        "metric": "broker_pending_count__mean",
                        "direction": "lower_is_better",
                        "baseline_mean": 9.0,
                        "intervention_mean": 1.2,
                        "absolute_change": -7.8,
                        "relative_change_pct": -86.67,
                        "ci95_low": -8.5,
                        "ci95_high": -7.1,
                        "cohens_d": -6.2,
                        "improved": True,
                        "regressed": False,
                    }
                ],
            },
        },
        "measured_samples": [{"broker_pending_count": 9.0, "observation_timestamp": "2026-12-28T10:00:00Z"}],
        "observed_anomalies": ["broker_pending_count=9.0"],
        "read_only_observations": [{"query_id": "Q_BROKER_QUEUE", "value": 9.0}],
        "conformal_guarantee_preserved": True,
        "llm_model_used": "qwen2.5:3b",
        "llm_incident_narrative": "Broker queue backlog observed in read-only telemetry.",
        "llm_justification_narrative": "Narrative only; gates govern decisions.",
    }
    if extra:
        body.update(extra)
    return body


def _client(tmp_path: Path) -> tuple[TestClient, Path]:
    db_path = tmp_path / "approval_packages.db"
    app = create_app(RemediationConfig(db_path=db_path))
    return TestClient(app), db_path


def test_health_and_catalogue_mapping_cover_all_15_faults(tmp_path: Path) -> None:
    client, _ = _client(tmp_path)
    h = client.get("/remediation/health").json()
    assert h["status"] == "healthy"
    assert h["execution_enabled"] is False
    assert h["execution_status_invariant"] == "NOT_EXECUTED"

    cm = client.get("/remediation/catalogue-mapping").json()
    assert set(cm["eligible_mappings"].keys()) == set(ALL_FAULT_HYPOTHESES)
    assert "INT_NEGATIVE_CONTROL_NOOP" in cm["excluded_interventions"]
    assert "INT_AGGRESSIVE_BROKER_FLUSH" in cm["excluded_interventions"]
    assert any("schema_corruption" in d for d in cm["discrepancies"])

    for sf in SINGLE_FAULTS:
        resolved = resolve_eligible_intervention_id(sf)
        assert resolved is not None and resolved not in EXCLUDED_INTERVENTIONS
        assert resolved != "INT_MULTI_COMPONENT_FIX"
    for a, b in PAIR_FAULTS:
        assert resolve_eligible_intervention_id(pair_hypothesis_id(a, b)) == "INT_MULTI_COMPONENT_FIX"


def test_eligible_package_and_schema_corruption_discrepancy(tmp_path: Path) -> None:
    client, _ = _client(tmp_path)
    res = client.post(
        "/remediation/packages/generate",
        json=_eligible_payload(hypothesis="schema_corruption", intervention_id="INT_RESTORE_SCHEMA_CONFIG"),
    )
    assert res.status_code == 200
    pkg = res.json()
    assert pkg["approval_status"] == "PENDING_HUMAN_APPROVAL"
    assert pkg["execution_status"] == "NOT_EXECUTED"
    assert pkg["verified_root_cause"] == "schema_corruption"
    assert pkg["recommended_intervention"]["intervention_id"] == "INT_RESTORE_SCHEMA_CONFIG"
    assert pkg["recommended_intervention"]["catalogue_discrepancy_note"] == SCHEMA_CORRUPTION_DISCREPANCY_NOTE
    assert pkg["measured_telemetry"]["source_label"] == "EVALUATION_FIXTURE"
    assert pkg["llm_narrative"]["authoritative"] is False
    assert len(pkg["risks"]) >= 1
    assert len(pkg["validation_procedure"]) >= 1
    assert len(pkg["acceptance_criteria"]) >= 1
    assert len(pkg["monitoring_requirements"]) >= 1
    assert len(pkg["rollback_triggers"]) >= 1
    assert len(pkg["rollback_procedure"]) >= 1
    assert pkg["supporting_evidence_ids"] == ["EVD_TEST_L02_01"]


@pytest.mark.parametrize(
    "label,kwargs",
    [
        ("ambiguous", {"diagnosis_status": "AMBIGUOUS_DIAGNOSIS"}),
        ("unknown", {"diagnosis_status": "UNKNOWN_OR_OUT_OF_MODEL"}),
        ("normal", {"diagnosis_status": "NORMAL_OPERATION"}),
        ("invalid_evidence_gate", {"evidence_gate_decision": "EVIDENCE_PROVENANCE_FAILURE"}),
        ("unverified_manifest", {"manifest_verified": False}),
        ("tampered_integrity", {"integrity_valid": False}),
        ("unsafe_intervention", {"rehearsal_decision": "UNSAFE_INTERVENTION", "safety_verdict": "UNSAFE_IN_SIMULATION"}),
        ("excluded_aggressive_flush", {"intervention_id": "INT_AGGRESSIVE_BROKER_FLUSH"}),
        ("excluded_noop", {"intervention_id": "INT_NEGATIVE_CONTROL_NOOP"}),
        ("wrong_target_mapping", {"hypothesis": "consumer_slowdown", "intervention_id": "INT_INCREASE_BROKER_DRAIN"}),
    ],
)
def test_ineligible_cases_are_strictly_blocked(tmp_path: Path, label: str, kwargs: Dict[str, Any]) -> None:
    client, _ = _client(tmp_path)
    res = client.post("/remediation/packages/generate", json=_eligible_payload(**kwargs))
    assert res.status_code == 200, label
    pkg = res.json()
    assert pkg["approval_status"] == "BLOCKED_INELIGIBLE", label
    assert pkg["execution_status"] == "NOT_EXECUTED", label
    assert pkg["recommended_intervention"] is None, label
    assert len(pkg["eligibility_reasons"]) >= 1, label

    # Attempting to approve a blocked package MUST fail with HTTP 400
    bad_approve = client.post(
        f"/remediation/packages/{pkg['package_id']}/decision",
        json={"approver_id": "alice", "decision": "APPROVE", "rationale": "try bypass"},
    )
    assert bad_approve.status_code == 400, label


def test_incomplete_package_missing_risk_validation_rollback(tmp_path: Path) -> None:
    client, _ = _client(tmp_path)
    res = client.post(
        "/remediation/packages/generate",
        json=_eligible_payload(
            extra={
                "override_risks": [],
                "override_validation_procedure": [],
                "override_rollback_procedure": [],
            }
        ),
    )
    assert res.status_code == 200
    pkg = res.json()
    assert pkg["approval_status"] == "INCOMPLETE_PACKAGE"
    assert pkg["recommended_intervention"] is None
    assert pkg["execution_status"] == "NOT_EXECUTED"
    assert len(pkg["eligibility_reasons"]) == 3

    bad_approve = client.post(
        f"/remediation/packages/{pkg['package_id']}/decision",
        json={"approver_id": "alice", "decision": "APPROVE"},
    )
    assert bad_approve.status_code == 400


def test_human_decisions_persist_and_stay_not_executed_with_immutable_audit(tmp_path: Path) -> None:
    client, db_path = _client(tmp_path)

    # 1. APPROVE flow
    p1 = client.post("/remediation/packages/generate", json=_eligible_payload()).json()
    r1 = client.post(
        f"/remediation/packages/{p1['package_id']}/decision",
        json={"approver_id": "sre-alice", "approver_role": "SRE Lead", "decision": "APPROVE", "rationale": "Verified safe in twin."},
    )
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["approval_status"] == "APPROVED_NOT_EXECUTED"
    assert d1["execution_status"] == "NOT_EXECUTED"
    assert d1["human_approver"]["approver_id"] == "sre-alice"
    assert d1["human_approver"]["rationale"] == "Verified safe in twin."

    # 2. REJECT flow
    p2 = client.post("/remediation/packages/generate", json=_eligible_payload()).json()
    d2 = client.post(
        f"/remediation/packages/{p2['package_id']}/decision",
        json={"approver_id": "sre-bob", "decision": "REJECT", "rationale": "Wait for maintenance window."},
    ).json()
    assert d2["approval_status"] == "REJECTED"
    assert d2["execution_status"] == "NOT_EXECUTED"

    # 3. REQUEST_MODIFICATIONS -> APPROVE flow
    p3 = client.post("/remediation/packages/generate", json=_eligible_payload()).json()
    d3a = client.post(
        f"/remediation/packages/{p3['package_id']}/decision",
        json={"approver_id": "sre-carol", "decision": "REQUEST_MODIFICATIONS", "rationale": "Lower restore_fraction."},
    ).json()
    assert d3a["approval_status"] == "MODIFICATIONS_REQUESTED"
    assert d3a["execution_status"] == "NOT_EXECUTED"
    d3b = client.post(
        f"/remediation/packages/{p3['package_id']}/decision",
        json={"approver_id": "sre-carol", "decision": "APPROVE", "rationale": "Updated plan reviewed."},
    ).json()
    assert d3b["approval_status"] == "APPROVED_NOT_EXECUTED"
    assert d3b["execution_status"] == "NOT_EXECUTED"

    audit3 = client.get(f"/remediation/packages/{p3['package_id']}/audit").json()
    assert [a["event_type"] for a in audit3] == [
        "PACKAGE_CREATED",
        "HUMAN_DECISION_REQUEST_MODIFICATIONS",
        "HUMAN_DECISION_APPROVE",
    ]
    assert all(a["execution_status"] == "NOT_EXECUTED" for a in audit3)

    # 4. SQLite engine-level immutability check (UPDATE / DELETE rejected by triggers)
    with sqlite3.connect(str(db_path)) as conn:
        with pytest.raises(sqlite3.IntegrityError, match="immutable"):
            conn.execute("UPDATE approval_audit_log SET rationale = 'tampered'")
        with pytest.raises(sqlite3.IntegrityError, match="immutable"):
            conn.execute("DELETE FROM approval_audit_log")


def test_execution_status_cannot_be_overridden_in_schema() -> None:
    with pytest.raises(ValidationError):
        ApprovalPackage(
            package_id="PKG_BAD",
            experiment_id="EXP_1",
            incident_summary="x",
            diagnosis_status="ACCEPTED_KNOWN_DIAGNOSIS",
            provenance_and_integrity={"evidence_gate_decision": "VERIFIED_DIAGNOSIS", "manifest_verified": True},
            technical_justification="x",
            expected_impact={"simulation_version": "cf-sim-v1.0", "rehearsal_decision": "REHEARSAL_APPROVED"},
            measured_telemetry={},
            created_at="2026-12-28T00:00:00Z",
            updated_at="2026-12-28T00:00:00Z",
            approval_status=ApprovalStatus.APPROVED_NOT_EXECUTED,
            execution_status="EXECUTED",  # type: ignore[arg-type]
        )


def test_phase9_ast_isolation_no_live_write_or_fault_imports() -> None:
    forbidden = (
        "fault_injector",
        "ground_truth",
        "logistics_platform.producer_api",
        "logistics_platform.broker",
        "logistics_platform.consumer",
        "logistics_platform.schema_validator",
        "logistics_platform.processor",
        "httpx",
        "requests",
        "subprocess",
    )
    root = Path("tracewise/remediation")
    for py_file in root.glob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith(forbidden), f"{py_file}: forbidden import {alias.name}"
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert not node.module.startswith(forbidden), f"{py_file}: forbidden from-import {node.module}"


def test_phase9_token_auth_and_auth_mode_header(tmp_path: Path) -> None:
    # Default loopback demo mode exposes explicit self-declared auth_mode header
    demo_app = create_app(RemediationConfig(db_path=tmp_path / "demo.db", api_token=None))
    demo_client = TestClient(demo_app)
    assert demo_client.get("/remediation/health").json()["auth_mode"] == "LOCALHOST_DEMO_SELF_DECLARED"
    r_demo = demo_client.post("/remediation/packages/generate", json=_eligible_payload())
    assert r_demo.status_code == 200
    assert r_demo.headers.get("X-Tracewise-Auth-Mode") == "LOCALHOST_DEMO_SELF_DECLARED"

    # Configured token mode strictly enforces X-Remediation-Token on mutating endpoints
    auth_app = create_app(RemediationConfig(db_path=tmp_path / "auth.db", api_token="unit-test-secret"))
    auth_client = TestClient(auth_app)
    assert auth_client.get("/remediation/health").json()["auth_mode"] == "TOKEN_REQUIRED"

    assert auth_client.post("/remediation/packages/generate", json=_eligible_payload()).status_code == 401
    assert (
        auth_client.post(
            "/remediation/packages/generate",
            json=_eligible_payload(),
            headers={"X-Remediation-Token": "wrong"},
        ).status_code
        == 401
    )
    ok = auth_client.post(
        "/remediation/packages/generate",
        json=_eligible_payload(),
        headers={"X-Remediation-Token": "unit-test-secret"},
    )
    assert ok.status_code == 200
    assert ok.headers.get("X-Tracewise-Auth-Mode") == "TOKEN_REQUIRED"
    pkg_id = ok.json()["package_id"]
    assert (
        auth_client.post(
            f"/remediation/packages/{pkg_id}/decision",
            json={"approver_id": "sec-lead", "decision": "APPROVE"},
        ).status_code
        == 401
    )
    approved = auth_client.post(
        f"/remediation/packages/{pkg_id}/decision",
        json={"approver_id": "sec-lead", "decision": "APPROVE"},
        headers={"X-Remediation-Token": "unit-test-secret"},
    )
    assert approved.status_code == 200
    assert approved.json()["execution_status"] == "NOT_EXECUTED"
