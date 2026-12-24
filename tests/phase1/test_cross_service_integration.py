"""Cross-service live multi-process integration test for Phase 1."""

from __future__ import annotations

import time
from pathlib import Path
from uuid import uuid4

import httpx

from logistics_platform.common.telemetry import format_traceparent
from scripts.run_local_platform import start_platform, stop_platform


def test_live_multiprocess_event_flow_and_telemetry(tmp_path: Path) -> None:
    procs, urls = start_platform(data_dir=tmp_path / "platform_data", port_offset=200)
    try:
        # 1. Verify all 6 independent services are healthy
        for name, url in urls.items():
            r = httpx.get(f"{url}/health", timeout=2.0)
            assert r.status_code == 200, f"{name} unhealthy: {r.text}"

        # 2. Allow continuous generator + consumer + telemetry scraper to run
        time.sleep(2.5)

        # 3. Publish a custom traced valid event through Producer API
        custom_tid = uuid4().hex
        custom_sid = uuid4().hex[:16]
        custom_evt = {
            "event_id": "EVT_CUSTOM_TRACE_001",
            "shipment_id": "SHP_CUSTOM_9001",
            "hub_id": "CHENNAI_01",
            "status": "IN_TRANSIT",
            "event_type": "STATUS_UPDATED",
            "timestamp": "2026-12-21T10:30:00Z",
            "weight_kg": 3.5,
            "schema_version": "1.0",
        }
        pub_resp = httpx.post(
            f"{urls['producer']}/events",
            json=custom_evt,
            headers={"traceparent": format_traceparent(custom_tid, custom_sid), "x-request-id": "REQ_TEST_001"},
            timeout=3.0,
        )
        assert pub_resp.status_code == 200

        # 4. Publish an invalid event and confirm it is dead-lettered
        bad_evt = {
            "event_id": "EVT_INVALID_001",
            "shipment_id": "SHP_BAD_001",
            "hub_id": "MUMBAI_02",
            "status": "UNKNOWN_STATE",
            "event_type": "STATUS_UPDATED",
            "timestamp": "2026-12-21T10:31:00Z",
            "weight_kg": 1.0,
            "schema_version": "1.0",
        }
        bad_resp = httpx.post(f"{urls['producer']}/events", json=bad_evt, timeout=3.0)
        assert bad_resp.status_code == 200

        # Wait for consumer to process both events
        deadline = time.monotonic() + 8.0
        found_shipment = False
        while time.monotonic() < deadline:
            r = httpx.get(f"{urls['processor']}/shipments/SHP_CUSTOM_9001", timeout=2.0)
            if r.status_code == 200:
                found_shipment = True
                data = r.json()
                assert data["current_status"] == "IN_TRANSIT"
                assert any(e["event_id"] == "EVT_CUSTOM_TRACE_001" for e in data["events"])
                break
            time.sleep(0.25)
        assert found_shipment, "Custom traced shipment was not persisted by processor"

        # 5. Check broker metrics (acked + dead-lettered)
        bm = httpx.get(f"{urls['broker']}/streams/shipment_events/metrics", timeout=2.0).json()
        assert bm["acked_count"] >= 3
        assert bm["dead_letter_count"] >= 1

        # 6. Check telemetry snapshot, logs, and distributed traces
        snap = httpx.get(f"{urls['telemetry']}/snapshot?refresh=true", timeout=3.0).json()
        for svc in ("producer", "broker", "consumer", "schema_validator", "processor"):
            assert snap["services_health"][svc]["status"] == "UP"
            assert svc in snap["services_metrics"]

        logs = httpx.get(
            f"{urls['telemetry']}/logs",
            params={"trace_id": custom_tid, "limit": 50},
            timeout=2.0,
        ).json()
        logged_services = {entry["service"] for entry in logs}
        assert {"producer", "broker", "consumer", "processor"}.issubset(logged_services)

        spans = httpx.get(
            f"{urls['telemetry']}/traces",
            params={"trace_id": custom_tid, "limit": 50},
            timeout=2.0,
        ).json()
        span_services = {s["service"] for s in spans}
        assert {"producer", "broker", "consumer", "schema_validator", "processor"}.issubset(span_services)

        # 7. Verify service failure observability: terminate schema_validator and scrape
        for name, proc in procs:
            if name == "schema_validator":
                proc.terminate()
                proc.wait(timeout=5.0)
                break

        snap_after = httpx.get(f"{urls['telemetry']}/snapshot?refresh=true", timeout=5.0).json()
        assert snap_after["services_health"]["schema_validator"]["status"] == "DOWN"
    finally:
        stop_platform(procs)
