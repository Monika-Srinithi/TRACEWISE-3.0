"""Unit tests for Phase 2 fault catalogue, state machine, seed reproducibility, and API auth."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from fault_injector.app import create_app
from fault_injector.catalogue import CreateExperimentRequest, FaultSpec
from fault_injector.controller import FaultController, FaultInjectionError
from fault_injector.ground_truth import (
    ExperimentStatus,
    GroundTruthStore,
    StateTransitionError,
)
from logistics_platform.common.fault_hooks import FaultHookState, RuntimeFaultParams


def test_fault_catalogue_parameter_validation() -> None:
    with pytest.raises(ValueError, match="Unsupported fault_type"):
        FaultSpec(fault_type="alien_invasion")

    with pytest.raises(ValueError, match="out of bounds"):
        FaultSpec(fault_type="consumer_slowdown", parameters={"delay_ms": 99999.0})

    with pytest.raises(ValueError, match="Unknown parameter"):
        FaultSpec(fault_type="broker_backlog", parameters={"bogus": 1.0})

    with pytest.raises(ValueError, match="two distinct fault types"):
        CreateExperimentRequest(
            faults=[
                FaultSpec(fault_type="consumer_slowdown"),
                FaultSpec(fault_type="consumer_slowdown"),
            ]
        )


def test_seed_reproducibility_in_fault_hook() -> None:
    s1 = FaultHookState("producer")
    s2 = FaultHookState("producer")
    s1.apply(RuntimeFaultParams(corruption_rate=0.5, seed=777))
    s2.apply(RuntimeFaultParams(corruption_rate=0.5, seed=777))

    base = {"event_id": "E1", "status": "IN_TRANSIT", "weight_kg": 5.0}
    seq1 = [s1.maybe_corrupt_event(base)["status"] for _ in range(25)]
    seq2 = [s2.maybe_corrupt_event(base)["status"] for _ in range(25)]
    assert seq1 == seq2
    assert "CORRUPTED_SCHEMA_STATE" in seq1
    assert "IN_TRANSIT" in seq1


def test_lifecycle_state_transitions_and_rejection(tmp_path: Path) -> None:
    store = GroundTruthStore(tmp_path / "gt.db")
    store.create_experiment(
        experiment_id="EXP_1",
        mode="SINGLE",
        seed=42,
        faults=[
            {
                "fault_id": "FLT_1",
                "fault_type": "processor_slowdown",
                "target_service": "processor",
                "parameters": {"delay_ms": 200.0},
            }
        ],
        expected_impact={"processor.latency_avg_ms": "UP"},
        software_version="1.0.0",
    )
    store.transition_experiment("EXP_1", ExperimentStatus.VALIDATED)
    store.transition_experiment("EXP_1", ExperimentStatus.RUNNING, started_at="2026-12-21T00:00:00Z")
    store.transition_experiment("EXP_1", ExperimentStatus.STOPPING)
    done = store.transition_experiment(
        "EXP_1", ExperimentStatus.COMPLETED, ended_at="2026-12-21T00:01:00Z", recovery_status="RECOVERED"
    )
    assert done["status"] == "COMPLETED"

    with pytest.raises(StateTransitionError):
        store.transition_experiment("EXP_1", ExperimentStatus.RUNNING)


def test_failed_injection_recorded_and_not_silent(tmp_path: Path) -> None:
    store = GroundTruthStore(tmp_path / "gt.db")
    ctrl = FaultController(
        store=store,
        service_urls={"processor": "http://127.0.0.1:59999"},
        controller_token="tok",
    )
    exp = ctrl.create_experiment(
        CreateExperimentRequest(
            experiment_id="EXP_FAIL",
            faults=[FaultSpec(fault_type="processor_slowdown")],
            seed=10,
        )
    )
    assert exp["status"] == "VALIDATED"

    with pytest.raises(FaultInjectionError):
        ctrl.start_experiment("EXP_FAIL")

    failed = store.get_experiment("EXP_FAIL")
    assert failed is not None
    assert failed["status"] == "FAILED"
    assert failed["injections"][0]["status"] == "FAILED"


def test_controller_api_auth_and_recovery(tmp_path: Path) -> None:
    app = create_app(
        gt_db_path=tmp_path / "gt.db",
        service_urls={"producer": "http://127.0.0.1:59998"},
        controller_token="secret-tok",
    )
    client = TestClient(app)

    assert client.get("/health").status_code == 200
    assert client.get("/fault-catalogue").status_code == 200
    assert client.get("/experiments").status_code == 403

    hdr = {"x-fault-controller-token": "secret-tok"}
    r = client.post(
        "/experiments",
        json={"faults": [{"fault_type": "producer_slowdown"}], "seed": 5},
        headers=hdr,
    )
    assert r.status_code == 200
    exp_id = r.json()["experiment_id"]

    # Idempotent cancel of validated experiment via stop
    stop_r = client.post(f"/experiments/{exp_id}/stop", headers=hdr)
    assert stop_r.status_code == 200
    assert stop_r.json()["status"] == "CANCELLED"
    stop_r2 = client.post(f"/experiments/{exp_id}/stop", headers=hdr)
    assert stop_r2.status_code == 200
    assert stop_r2.json()["status"] == "CANCELLED"
