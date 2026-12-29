"""Native multi-process launcher for all 14 TRACEWISE 3.0 backend services (Phases 1–9 + Agents)."""

from __future__ import annotations

import argparse
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Dict, List, Tuple

import httpx

SERVICES: List[Tuple[str, str, int, bool, str]] = [
    ("telemetry", "logistics_platform.telemetry.app:app", 8006, False, "/health"),
    ("broker", "logistics_platform.broker.app:app", 8002, False, "/health"),
    ("schema_validator", "logistics_platform.schema_validator.app:app", 8004, False, "/health"),
    ("processor", "logistics_platform.processor.app:app", 8005, False, "/health"),
    ("producer", "logistics_platform.producer_api.app:app", 8001, False, "/health"),
    ("consumer", "logistics_platform.consumer.app:app", 8003, False, "/health"),
    ("fault_controller", "fault_injector.app:create_app", 8007, True, "/health"),
    ("diagnosis_p4", "tracewise.diagnosis.inference_service:create_app", 8014, True, "/health"),
    ("abstention_p5", "tracewise.abstention.inference_service:create_app", 8015, True, "/health"),
    ("investigation_p6", "tracewise.investigation.inference_service:create_app", 8016, True, "/health"),
    ("evidence_p7", "tracewise.evidence_verification.inference_service:create_app", 8017, True, "/evidence/health"),
    ("counterfactual_p8", "tracewise.counterfactual.inference_service:create_counterfactual_app", 8018, True, "/counterfactual/health"),
    ("remediation_p9", "tracewise.remediation.inference_service:create_app", 8020, True, "/remediation/health"),
    ("agents_orchestrator", "tracewise.agents.inference_service:create_app", 8019, True, "/agents/health"),
]


def wait_for_health(url: str, timeout_sec: float = 45.0) -> Dict:
    deadline = time.monotonic() + timeout_sec
    last_err = None
    while time.monotonic() < deadline:
        try:
            r = httpx.get(url, timeout=2.0)
            if r.status_code == 200:
                return r.json()
        except Exception as exc:
            last_err = exc
        time.sleep(0.3)
    raise TimeoutError(f"Health check timed out for {url}: {last_err}")


def start_full_stack(data_dir: Path) -> List[Tuple[str, int, subprocess.Popen]]:
    data_dir.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["PYTHONPATH"] = str(Path(__file__).resolve().parent.parent)
    env["TW_DATA_DIR"] = str(data_dir)
    env["TW_GROUND_TRUTH_DB"] = str(data_dir / "ground_truth.db")
    env["TW_PRODUCER_URL"] = "http://127.0.0.1:8001"
    env["TW_BROKER_URL"] = "http://127.0.0.1:8002"
    env["TW_CONSUMER_URL"] = "http://127.0.0.1:8003"
    env["TW_VALIDATOR_URL"] = "http://127.0.0.1:8004"
    env["TW_PROCESSOR_URL"] = "http://127.0.0.1:8005"
    env["TW_TELEMETRY_URL"] = "http://127.0.0.1:8006"
    env.setdefault("TW_AUTO_GENERATE", "1")
    env.setdefault("TW_AUTO_CONSUME", "1")
    env.setdefault("TW_AUTO_SCRAPE", "1")

    procs: List[Tuple[str, int, subprocess.Popen]] = []
    for name, mod, port, is_factory, _ in SERVICES:
        cmd = [
            sys.executable, "-m", "uvicorn", mod,
            "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning",
        ]
        if is_factory:
            cmd.append("--factory")
        procs.append((name, port, subprocess.Popen(cmd, env=env)))

    try:
        for name, mod, port, _, health_path in SERVICES:
            url = f"http://127.0.0.1:{port}{health_path}"
            body = wait_for_health(url)
            print(f"[UP] {name:20s} :{port} -> {body.get('status', 'ok')}")
    except Exception:
        stop_full_stack(procs)
        raise

    return procs


def stop_full_stack(procs: List[Tuple[str, int, subprocess.Popen]]) -> None:
    for _, _, proc in reversed(procs):
        if proc.poll() is None:
            proc.terminate()
    deadline = time.monotonic() + 10.0
    for _, _, proc in procs:
        if proc.poll() is None:
            rem = max(0.2, deadline - time.monotonic())
            try:
                proc.wait(timeout=rem)
            except subprocess.TimeoutExpired:
                proc.kill()
    print("[DOWN] All 14 TRACEWISE services stopped.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Start all 14 TRACEWISE 3.0 backend services.")
    parser.add_argument("--data-dir", type=Path, default=Path("data/local_runtime"))
    args = parser.parse_args()

    procs = start_full_stack(args.data_dir)
    print("\nAll 14 services healthy (including Phase 9 Remediation Gate on :8020, NOT_EXECUTED).")
    print("Start the frontend separately: cd frontend && npm run dev")
    print("Press Ctrl+C to shut down cleanly.")

    def _handle(_sig, _frame):
        stop_full_stack(procs)
        sys.exit(0)

    signal.signal(signal.SIGINT, _handle)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _handle)

    while True:
        time.sleep(1.0)


if __name__ == "__main__":
    main()
