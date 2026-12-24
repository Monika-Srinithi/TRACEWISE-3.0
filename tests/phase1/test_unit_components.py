"""Unit tests for Phase 1 logistics platform components."""

from __future__ import annotations

from pathlib import Path

from logistics_platform.broker.app import SQLiteStreamStore
from logistics_platform.common.schemas import ShipmentEvent
from logistics_platform.common.telemetry import (
    MetricsRecorder,
    format_traceparent,
    parse_traceparent,
)
from logistics_platform.producer_api.app import LogisticsEventGenerator
from logistics_platform.schema_validator.app import validate_event_payload


def test_metrics_recorder_percentiles_and_errors() -> None:
    rec = MetricsRecorder("test_svc", window_sec=10.0)
    for lat in [10.0, 20.0, 30.0, 40.0, 100.0]:
        rec.record(lat, is_error=(lat == 100.0))
    snap = rec.snapshot()
    assert snap.request_count == 5
    assert snap.error_count == 1
    assert snap.error_rate == 0.2
    assert snap.latency_p50_ms == 30.0
    assert snap.latency_p99_ms >= 90.0
    assert snap.throughput_rps > 0.0


def test_sqlite_stream_store_lifecycle(tmp_path: Path) -> None:
    store = SQLiteStreamStore(tmp_path / "broker.db")
    m1 = store.publish("shipments", {"event_id": "EVT_1"}, trace_id="abc", request_id="REQ_1")
    m2 = store.publish("shipments", {"event_id": "EVT_2"}, trace_id="def", request_id="REQ_2")
    assert m1.message_id < m2.message_id

    batch = store.consume("shipments", batch_size=1)
    assert len(batch) == 1
    assert batch[0].payload["event_id"] == "EVT_1"
    assert batch[0].status == "IN_FLIGHT"

    assert store.ack("shipments", batch[0].message_id, dead_letter=False) is True

    batch2 = store.consume("shipments", batch_size=5)
    assert len(batch2) == 1
    assert store.ack("shipments", batch2[0].message_id, dead_letter=True, reason="bad") is True

    sm = store.stream_metrics("shipments")
    assert sm["acked_count"] == 1
    assert sm["dead_letter_count"] == 1
    assert sm["queue_backlog"] == 0


def test_schema_validator_accepts_and_rejects() -> None:
    valid_evt = ShipmentEvent(
        event_id="EVT_1001",
        shipment_id="SHP_5001",
        hub_id="CHENNAI_01",
        status="IN_TRANSIT",
        weight_kg=4.2,
    ).model_dump()
    res_ok = validate_event_payload(valid_evt)
    assert res_ok.valid is True
    assert res_ok.errors == []

    bad_evt = {
        "event_id": "EVT_BAD",
        "shipment_id": "SHP_BAD",
        "hub_id": "CHENNAI_01",
        "status": "TELEPORTED",
        "event_type": "STATUS_UPDATED",
        "timestamp": "2026-12-21T10:30:00Z",
        "weight_kg": -2.0,
        "schema_version": "9.9",
    }
    res_bad = validate_event_payload(bad_evt)
    assert res_bad.valid is False
    assert len(res_bad.errors) == 3


def test_generator_produces_valid_events() -> None:
    gen = LogisticsEventGenerator(seed=123)
    for _ in range(20):
        evt = gen.next_event()
        res = validate_event_payload(evt.model_dump())
        assert res.valid is True


def test_traceparent_roundtrip() -> None:
    tid = "a" * 32
    sid = "b" * 16
    hdr = format_traceparent(tid, sid)
    parsed_tid, parsed_sid = parse_traceparent(hdr)
    assert parsed_tid == tid
    assert parsed_sid == sid
