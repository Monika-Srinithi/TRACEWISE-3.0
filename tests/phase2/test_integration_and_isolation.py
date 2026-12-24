"""Live cross-service integration & isolation tests for Phase 2."""

from __future__ import annotations

import sqlite3
import time
from pathlib import Path

import httpx
import pytest

from fault_injector.catalogue import CreateExperimentRequest, FaultSpec
from fault_injector.controller import FaultController, TargetConflictError
from fault_injector.ground_truth import GroundTruthStore
from logistics_platform.common.fault_hooks import DEFAULT_CONTROLLER_TOKEN
from scripts.run_local_platform import start_platform, stop_platform


def _get_metrics(url: str) -> dict:
    return httpx.get(f"{url}/metrics", timeout=2.0).json()


def _get_broker_stream_metrics(broker_url: str) -> dict:
    return httpx.get(f"{broker_url}/streams/shipment_events/metrics", timeout=2.0).json()


def test_all_faults_measurable_effects_recovery_and_isolation(tmp_path: Path) -> None:
    platform_dir = tmp_path / "platform_data"
    gt_db = tmp_path / "gt_data" / "ground_truth.db"
    procs, urls = start_platform(data_dir=platform_dir, port_offset=400)

    store = GroundTruthStore(gt_db)
    ctrl = FaultController(
        store=store,
        service_urls={
            "producer": urls["producer"],
            "broker": urls["broker"],
            "consumer": urls["consumer"],
            "schema_validator": urls["schema_validator"],
            "processor": urls["processor"],
        },
        controller_token=DEFAULT_CONTROLLER_TOKEN,
    )

    try:
        # Warmup baseline
        time.sleep(2.0)

        # 1. Producer slowdown: interval_multiplier=12.0 -> interval 3.0s
        exp1 = ctrl.create_experiment(
            CreateExperimentRequest(
                faults=[FaultSpec(fault_type="producer_slowdown", parameters={"interval_multiplier": 12.0})],
                seed=101,
            )
        )
        ctrl.start_experiment(exp1["experiment_id"])
        base_gen = _get_metrics(urls["producer"])["extra"]["generated_count"]
        time.sleep(2.0)
        slow_gen = _get_metrics(urls["producer"])["extra"]["generated_count"]
        assert (slow_gen - base_gen) <= 2
        ctrl.stop_experiment(exp1["experiment_id"])
        time.sleep(2.0)

        # 2. Broker backlog: visibility_delay_sec=2.5 -> pending_count grows
        exp2 = ctrl.create_experiment(
            CreateExperimentRequest(
                faults=[FaultSpec(fault_type="broker_backlog", parameters={"visibility_delay_sec": 2.5})],
                seed=102,
            )
        )
        ctrl.start_experiment(exp2["experiment_id"])
        time.sleep(1.8)
        bm_during = _get_broker_stream_metrics(urls["broker"])
        assert bm_during["pending_count"] >= 2
        ctrl.stop_experiment(exp2["experiment_id"])
        time.sleep(1.2)
        bm_after = _get_broker_stream_metrics(urls["broker"])
        assert bm_after["pending_count"] <= bm_during["pending_count"]

        # 3. Consumer slowdown: delay_ms=300.0 -> consumer latency_avg_ms jumps
        exp3 = ctrl.create_experiment(
            CreateExperimentRequest(
                faults=[FaultSpec(fault_type="consumer_slowdown", parameters={"delay_ms": 300.0})],
                seed=103,
            )
        )
        ctrl.start_experiment(exp3["experiment_id"])
        time.sleep(2.0)
        cm_during = _get_metrics(urls["consumer"])
        assert cm_during["latency_p95_ms"] >= 250.0
        ctrl.stop_experiment(exp3["experiment_id"])

        # 4. Schema corruption: corruption_rate=1.0 -> invalid_count & dead_letter_count jump
        sv_before = _get_metrics(urls["schema_validator"])["extra"]["invalid_count"]
        dl_before = _get_broker_stream_metrics(urls["broker"])["dead_letter_count"]
        exp4 = ctrl.create_experiment(
            CreateExperimentRequest(
                faults=[FaultSpec(fault_type="schema_corruption", parameters={"corruption_rate": 1.0})],
                seed=104,
            )
        )
        ctrl.start_experiment(exp4["experiment_id"])
        time.sleep(1.8)
        sv_during = _get_metrics(urls["schema_validator"])["extra"]["invalid_count"]
        dl_during = _get_broker_stream_metrics(urls["broker"])["dead_letter_count"]
        assert sv_during > sv_before
        assert dl_during > dl_before
        ctrl.stop_experiment(exp4["experiment_id"])

        # 5. Processor slowdown: delay_ms=250.0 -> processor latency_p95_ms jumps
        exp5 = ctrl.create_experiment(
            CreateExperimentRequest(
                faults=[FaultSpec(fault_type="processor_slowdown", parameters={"delay_ms": 250.0})],
                seed=105,
            )
        )
        ctrl.start_experiment(exp5["experiment_id"])
        time.sleep(2.0)
        pm_during = _get_metrics(urls["processor"])
        assert pm_during["latency_p95_ms"] >= 200.0
        ctrl.stop_experiment(exp5["experiment_id"])

        # 6. Pair fault: broker_backlog + processor_slowdown + conflict check
        exp_pair = ctrl.create_experiment(
            CreateExperimentRequest(
                faults=[
                    FaultSpec(fault_type="broker_backlog", parameters={"visibility_delay_sec": 2.0}),
                    FaultSpec(fault_type="processor_slowdown", parameters={"delay_ms": 200.0}),
                ],
                seed=200,
            )
        )
        ctrl.start_experiment(exp_pair["experiment_id"])

        # Conflicting experiment on broker must be rejected
        exp_conflict = ctrl.create_experiment(
            CreateExperimentRequest(
                faults=[FaultSpec(fault_type="broker_backlog", parameters={"visibility_delay_sec": 1.5})],
                seed=201,
            )
        )
        with pytest.raises(TargetConflictError):
            ctrl.start_experiment(exp_conflict["experiment_id"])

        # Interrupted recovery clears running pair experiment
        recovered = ctrl.recover_interrupted()
        assert len(recovered) == 1
        assert recovered[0]["status"] == "COMPLETED"
        assert recovered[0]["recovery_status"] == "RECOVERED"

        # 7. Isolation checks:
        # 7a. Unauthenticated fault control call must be rejected with 403
        unauth = httpx.post(f"{urls['processor']}/_control/fault", json={"delay_ms": 500.0}, timeout=2.0)
        assert unauth.status_code == 403

        # 7b. Telemetry snapshot, logs, and traces must not contain ground-truth labels or experiment IDs
        snap_text = httpx.get(f"{urls['telemetry']}/snapshot?refresh=true", timeout=3.0).text
        logs_text = httpx.get(f"{urls['telemetry']}/logs?limit=200", timeout=2.0).text
        for forbidden in ("EXP_", "FLT_", "producer_slowdown", "broker_backlog", "schema_corruption", "processor_slowdown"):
            assert forbidden not in snap_text
            assert forbidden not in logs_text

        # 7c. Operational processor DB has no ground-truth tables
        ops_db = platform_dir / "operational.db"
        with sqlite3.connect(str(ops_db)) as conn:
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        assert "experiments" not in tables
        assert "injection_records" not in tables
    finally:
        stop_platform(procs)
