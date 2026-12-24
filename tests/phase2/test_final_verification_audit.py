"""Phase 2 Final Verification Audit: all 10 pair-faults, controller crash-recovery, and permission audit."""

from __future__ import annotations

import itertools
import os
import subprocess
import sys
import time
from pathlib import Path

import httpx

from fault_injector.catalogue import FAULT_CATALOGUE, CreateExperimentRequest, FaultSpec
from fault_injector.controller import FaultController
from fault_injector.ground_truth import GroundTruthStore
from logistics_platform.common.fault_hooks import DEFAULT_CONTROLLER_TOKEN
from scripts.run_local_platform import start_platform, stop_platform, wait_for_health

ALL_5_FAULTS = [
    "producer_slowdown",
    "broker_backlog",
    "consumer_slowdown",
    "schema_corruption",
    "processor_slowdown",
]
ALL_10_PAIRS = list(itertools.combinations(ALL_5_FAULTS, 2))


def _ctrl_hdr() -> dict[str, str]:
    return {"x-fault-controller-token": DEFAULT_CONTROLLER_TOKEN}


def _wait_for_fault_effect(fault_type: str, urls: dict[str, str], baseline: dict, timeout_sec: float = 4.5) -> dict:
    """Poll with bounded timeout until the expected fault effect is observed, preserving strict assertions."""
    if fault_type == "producer_slowdown":
        # Producer slowdown is a rate-reduction check over a >=2.5s window
        elapsed = time.monotonic() - baseline["t0"]
        if elapsed < 2.5:
            time.sleep(2.5 - elapsed)
        m = httpx.get(f"{urls['producer']}/metrics", timeout=2.0).json()
        delta = m["extra"]["generated_count"] - baseline["producer_gen"]
        assert delta <= 3, f"Expected producer_slowdown delta<=3, got {delta}"
        return {"producer_gen_delta": delta}

    deadline = time.monotonic() + timeout_sec
    last_val: dict = {}
    while time.monotonic() < deadline:
        if fault_type == "broker_backlog":
            bm = httpx.get(f"{urls['broker']}/streams/shipment_events/metrics", timeout=2.0).json()
            last_val = bm
            if bm["pending_count"] >= 1 and bm["total_published"] > baseline["total_published"]:
                return {"broker_pending": bm["pending_count"], "total_published": bm["total_published"]}
        elif fault_type == "consumer_slowdown":
            cm = httpx.get(f"{urls['consumer']}/metrics", timeout=2.0).json()
            last_val = cm
            if cm["latency_p99_ms"] >= 180.0:
                return {"consumer_p99_ms": cm["latency_p99_ms"]}
        elif fault_type == "schema_corruption":
            sv = httpx.get(f"{urls['schema_validator']}/metrics", timeout=2.0).json()
            bm = httpx.get(f"{urls['broker']}/streams/shipment_events/metrics", timeout=2.0).json()
            inv_delta = sv["extra"]["invalid_count"] - baseline["invalid_count"]
            dl_delta = bm["dead_letter_count"] - baseline["dead_letter_count"]
            last_val = {"invalid_delta": inv_delta, "dead_letter_delta": dl_delta}
            if inv_delta >= 1 and dl_delta >= 1:
                return last_val
        elif fault_type == "processor_slowdown":
            pm = httpx.get(f"{urls['processor']}/metrics", timeout=2.0).json()
            last_val = pm
            if pm["latency_p99_ms"] >= 180.0:
                return {"processor_p99_ms": pm["latency_p99_ms"]}
        else:
            raise AssertionError(f"Unknown fault {fault_type}")
        time.sleep(0.2)

    raise AssertionError(f"Timed out waiting for {fault_type} effect; last={last_val}")


def test_all_10_pair_faults_live_and_recovery(tmp_path: Path) -> None:
    assert len(ALL_10_PAIRS) == 10
    procs, urls = start_platform(data_dir=tmp_path / "platform_data", port_offset=500)
    store = GroundTruthStore(tmp_path / "gt_data" / "ground_truth.db")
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

    param_overrides = {
        "producer_slowdown": {"interval_multiplier": 12.0},
        "broker_backlog": {"visibility_delay_sec": 4.0},
        "consumer_slowdown": {"delay_ms": 250.0},
        "schema_corruption": {"corruption_rate": 1.0},
        "processor_slowdown": {"delay_ms": 250.0},
    }

    try:
        time.sleep(2.0)
        for idx, (f1, f2) in enumerate(ALL_10_PAIRS, start=1):
            exp = ctrl.create_experiment(
                CreateExperimentRequest(
                    experiment_id=f"EXP_PAIR_{idx:02d}",
                    faults=[
                        FaultSpec(fault_type=f1, parameters=param_overrides[f1]),
                        FaultSpec(fault_type=f2, parameters=param_overrides[f2]),
                    ],
                    seed=1000 + idx,
                )
            )
            ctrl.start_experiment(exp["experiment_id"])
            bm_base = httpx.get(f"{urls['broker']}/streams/shipment_events/metrics", timeout=2.0).json()
            baseline = {
                "t0": time.monotonic(),
                "producer_gen": httpx.get(f"{urls['producer']}/metrics", timeout=2.0).json()["extra"]["generated_count"],
                "invalid_count": httpx.get(f"{urls['schema_validator']}/metrics", timeout=2.0).json()["extra"]["invalid_count"],
                "dead_letter_count": bm_base["dead_letter_count"],
                "total_published": bm_base["total_published"],
            }

            _wait_for_fault_effect(f1, urls, baseline)
            _wait_for_fault_effect(f2, urls, baseline)

            stopped = ctrl.stop_experiment(exp["experiment_id"])
            assert stopped["status"] == "COMPLETED"
            assert stopped["recovery_status"] == "RECOVERED"

            # Verify target hooks are cleared
            for ftype in (f1, f2):
                tgt = FAULT_CATALOGUE[ftype].target_service
                hook_state = httpx.get(f"{urls[tgt]}/_control/fault", headers=_ctrl_hdr(), timeout=2.0).json()
                assert hook_state["active"] is False, f"Hook still active on {tgt} after stopping {f1}+{f2}"

            time.sleep(0.8)
    finally:
        stop_platform(procs)


def test_controller_process_crash_and_restart_recovery(tmp_path: Path) -> None:
    platform_dir = tmp_path / "platform_data"
    gt_db = tmp_path / "gt_data" / "ground_truth.db"
    procs, urls = start_platform(data_dir=platform_dir, port_offset=600)

    ctrl_port = 8607
    ctrl_url = f"http://127.0.0.1:{ctrl_port}"
    env = os.environ.copy()
    env["TW_GROUND_TRUTH_DB"] = str(gt_db)
    env["TW_PRODUCER_URL"] = urls["producer"]
    env["TW_BROKER_URL"] = urls["broker"]
    env["TW_CONSUMER_URL"] = urls["consumer"]
    env["TW_VALIDATOR_URL"] = urls["schema_validator"]
    env["TW_PROCESSOR_URL"] = urls["processor"]
    env["TW_FAULT_CONTROLLER_TOKEN"] = DEFAULT_CONTROLLER_TOKEN

    def _spawn_ctrl() -> subprocess.Popen:
        proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "fault_injector.app:app", "--host", "127.0.0.1", "--port", str(ctrl_port), "--log-level", "warning"],
            env=env,
        )
        assert wait_for_health(ctrl_url, timeout_sec=15.0)
        return proc

    ctrl_proc1 = None
    ctrl_proc2 = None
    try:
        ctrl_proc1 = _spawn_ctrl()
        r = httpx.post(
            f"{ctrl_url}/experiments",
            json={"experiment_id": "EXP_CRASH_01", "faults": [{"fault_type": "processor_slowdown", "parameters": {"delay_ms": 220.0}}], "seed": 99},
            headers=_ctrl_hdr(),
            timeout=3.0,
        )
        assert r.status_code == 200
        assert httpx.post(f"{ctrl_url}/experiments/EXP_CRASH_01/start", headers=_ctrl_hdr(), timeout=8.0).status_code == 200

        # Confirm fault hook is active on processor
        hook_active = httpx.get(f"{urls['processor']}/_control/fault", headers=_ctrl_hdr(), timeout=2.0).json()
        assert hook_active["active"] is True

        # Abruptly kill the controller OS process
        ctrl_proc1.kill()
        ctrl_proc1.wait(timeout=5.0)
        ctrl_proc1 = None

        # Restart a fresh controller OS process against the same ground_truth.db
        ctrl_proc2 = _spawn_ctrl()
        rec_resp = httpx.post(f"{ctrl_url}/experiments/recover", headers=_ctrl_hdr(), timeout=5.0)
        assert rec_resp.status_code == 200
        recovered = rec_resp.json()
        assert len(recovered) == 1
        assert recovered[0]["experiment_id"] == "EXP_CRASH_01"
        assert recovered[0]["status"] == "COMPLETED"
        assert recovered[0]["recovery_status"] == "RECOVERED"

        # Confirm processor fault hook is now cleared
        hook_after = httpx.get(f"{urls['processor']}/_control/fault", headers=_ctrl_hdr(), timeout=2.0).json()
        assert hook_after["active"] is False

        # Permission & error-response audit: no ground truth leaked in error responses or telemetry
        err_403 = httpx.get(f"{ctrl_url}/experiments/EXP_CRASH_01", timeout=2.0)
        assert err_403.status_code == 403
        assert "processor_slowdown" not in err_403.text
        err_404 = httpx.get(f"{ctrl_url}/experiments/DOES_NOT_EXIST", headers=_ctrl_hdr(), timeout=2.0)
        assert err_404.status_code == 404
        assert "processor_slowdown" not in err_404.text
    finally:
        for p in (ctrl_proc1, ctrl_proc2):
            if p is not None and p.poll() is None:
                p.terminate()
                p.wait(timeout=5.0)
        stop_platform(procs)
