"""Single native multi-process runner for the TRACEWISE 3.0 live logistics platform."""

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

SERVICES: List[Tuple[str, str, int]] = [
    ("telemetry", "logistics_platform.telemetry.app:app", 8006),
    ("broker", "logistics_platform.broker.app:app", 8002),
    ("schema_validator", "logistics_platform.schema_validator.app:app", 8004),
    ("processor", "logistics_platform.processor.app:app", 8005),
    ("producer", "logistics_platform.producer_api.app:app", 8001),
    ("consumer", "logistics_platform.consumer.app:app", 8003),
]


def wait_for_health(url: str, timeout_sec: float = 15.0) -> bool:
    deadline = time.monotonic() + timeout_sec
    while time.monotonic() < deadline:
        try:
            r = httpx.get(f"{url}/health", timeout=1.0)
            if r.status_code == 200:
                return True
        except Exception:
            pass
        time.sleep(0.25)
    return False


def start_platform(data_dir: Path, port_offset: int = 0) -> Tuple[List[Tuple[str, subprocess.Popen]], Dict[str, str]]:
    env = os.environ.copy()
    data_dir.mkdir(parents=True, exist_ok=True)
    urls = {name: f"http://127.0.0.1:{port + port_offset}" for name, _, port in SERVICES}

    env["TW_DATA_DIR"] = str(data_dir)
    env["TW_PRODUCER_URL"] = urls["producer"]
    env["TW_BROKER_URL"] = urls["broker"]
    env["TW_CONSUMER_URL"] = urls["consumer"]
    env["TW_VALIDATOR_URL"] = urls["schema_validator"]
    env["TW_PROCESSOR_URL"] = urls["processor"]
    env["TW_TELEMETRY_URL"] = urls["telemetry"]
    env.setdefault("TW_AUTO_GENERATE", "1")
    env.setdefault("TW_AUTO_CONSUME", "1")
    env.setdefault("TW_AUTO_SCRAPE", "1")

    procs: List[Tuple[str, subprocess.Popen]] = []
    for name, module_path, base_port in SERVICES:
        port = base_port + port_offset
        cmd = [
            sys.executable,
            "-m",
            "uvicorn",
            module_path,
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--log-level",
            "warning",
        ]
        proc = subprocess.Popen(cmd, env=env)
        procs.append((name, proc))

    for name, proc in procs:
        if proc.poll() is not None:
            stop_platform(procs)
            raise RuntimeError(f"Service {name} exited prematurely with code {proc.returncode}")
        if not wait_for_health(urls[name], timeout_sec=40.0):
            stop_platform(procs)
            raise TimeoutError(f"Service {name} failed health check at {urls[name]}/health")

    return procs, urls


def stop_platform(procs: List[Tuple[str, subprocess.Popen]]) -> None:
    for _, proc in reversed(procs):
        if proc.poll() is None:
            proc.terminate()
    deadline = time.monotonic() + 5.0
    for _, proc in reversed(procs):
        if proc.poll() is None:
            remaining = max(0.1, deadline - time.monotonic())
            try:
                proc.wait(timeout=remaining)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


def main() -> int:
    parser = argparse.ArgumentParser(description="Run TRACEWISE 3.0 live logistics platform locally.")
    parser.add_argument("--data-dir", type=Path, default=Path("data/platform"))
    parser.add_argument("--port-offset", type=int, default=0)
    parser.add_argument("--duration", type=float, default=0.0, help="Optional run duration in seconds (0 = until Ctrl+C)")
    args = parser.parse_args()

    procs, urls = start_platform(args.data_dir, port_offset=args.port_offset)
    print("TRACEWISE 3.0 Live Logistics Platform is UP:")
    for name, url in urls.items():
        print(f"  - {name:18s}: {url}")

    stopping = False

    def _handle_sig(_sig, _frame):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGINT, _handle_sig)
    signal.signal(signal.SIGTERM, _handle_sig)

    start_t = time.monotonic()
    try:
        while not stopping:
            for name, proc in procs:
                if proc.poll() is not None:
                    print(f"[ERROR] Service {name} exited unexpectedly (code={proc.returncode})")
                    stopping = True
                    break
            if args.duration > 0 and (time.monotonic() - start_t) >= args.duration:
                break
            time.sleep(0.5)
    finally:
        print("Shutting down all platform services...")
        stop_platform(procs)
        print("All platform services stopped cleanly.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
