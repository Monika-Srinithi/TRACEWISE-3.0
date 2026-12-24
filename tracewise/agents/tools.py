"""Approved read-only operational & cognitive service tools for TRACEWISE agents."""

from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import httpx

from tracewise.agents.schemas import ToolCallRecord


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


async def call_json_tool(
    *,
    tool_name: str,
    method: str,
    url: str,
    json_body: Optional[Dict[str, Any]] = None,
    headers: Optional[Dict[str, str]] = None,
    req_summary: Optional[Dict[str, Any]] = None,
    timeout: float = 15.0,
) -> Tuple[Optional[Any], ToolCallRecord]:
    """Execute an HTTP tool call and return (parsed_json_or_none, ToolCallRecord)."""
    t0 = time.perf_counter()
    ts = _utc_now()
    status_code: Optional[int] = None
    err: Optional[str] = None
    data: Optional[Any] = None

    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            if method.upper() == "GET":
                resp = await client.get(url, headers=headers)
            elif method.upper() == "POST":
                resp = await client.post(url, json=json_body, headers=headers)
            else:
                raise ValueError(f"Unsupported HTTP method for agent tool: {method}")
            status_code = resp.status_code
            resp.raise_for_status()
            data = resp.json()
    except Exception as exc:
        err = str(exc)

    duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    resp_summary: Dict[str, Any] = {}
    if isinstance(data, dict):
        for k in (
            "decision_status",
            "leading_hypothesis",
            "accepted_hypothesis",
            "gate_decision",
            "decision",
            "query_id",
            "value",
            "pending_count",
            "manifest_hash",
            "queries_executed",
            "final_status",
        ):
            if k in data:
                resp_summary[k] = data[k]
        if not resp_summary:
            resp_summary = {"keys": list(data.keys())[:8]}
    elif isinstance(data, list):
        resp_summary = {"count": len(data)}

    record = ToolCallRecord(
        tool_name=tool_name,
        endpoint=url,
        method=method.upper(),
        request_summary=req_summary or {},
        response_summary=resp_summary,
        status_code=status_code,
        duration_ms=duration_ms,
        timestamp=ts,
        error=err,
    )
    return data, record


def snapshot_to_sample(snap: Dict[str, Any], broker_metrics: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Convert Phase 1 /snapshot + /streams/shipment_events/metrics into a TelemetrySample dict."""
    sm = snap.get("services_metrics", {})
    sh = snap.get("services_health", {})
    unhealthy = sum(1 for v in sh.values() if v.get("status") != "UP")
    prod = sm.get("producer", {})
    broker = broker_metrics or sm.get("broker", {})
    cons = sm.get("consumer", {})
    val = sm.get("schema_validator", {})
    proc = sm.get("processor", {})
    return {
        "observation_timestamp": snap.get("observation_timestamp", _utc_now()),
        "producer_throughput_rps": prod.get("throughput_rps"),
        "producer_generated_count": (prod.get("extra") or {}).get("generated_count", prod.get("request_count")),
        "broker_pending_count": broker.get("pending_count"),
        "broker_dead_letter_count": broker.get("dead_letter_count"),
        "broker_queue_backlog": broker.get("queue_backlog"),
        "consumer_throughput_rps": cons.get("throughput_rps"),
        "consumer_latency_p50_ms": cons.get("latency_p50_ms"),
        "consumer_latency_p95_ms": cons.get("latency_p95_ms"),
        "consumer_latency_p99_ms": cons.get("latency_p99_ms"),
        "consumer_error_rate": cons.get("error_rate"),
        "validator_error_rate": val.get("error_rate"),
        "validator_invalid_count": (val.get("extra") or {}).get("invalid_count"),
        "validator_valid_count": (val.get("extra") or {}).get("valid_count"),
        "processor_throughput_rps": proc.get("throughput_rps"),
        "processor_latency_p50_ms": proc.get("latency_p50_ms"),
        "processor_latency_p95_ms": proc.get("latency_p95_ms"),
        "processor_latency_p99_ms": proc.get("latency_p99_ms"),
        "processor_error_rate": proc.get("error_rate"),
        "unhealthy_service_count": unhealthy,
    }


def build_feature_vector_from_samples(samples: List[Dict[str, Any]], coverage: float = 1.0) -> Dict[str, Any]:
    """Compute a Phase 3-compatible FeatureVector dict from TelemetrySample dicts."""
    def _avg(key: str) -> Optional[float]:
        vals = [float(s[key]) for s in samples if s.get(key) is not None]
        return sum(vals) / len(vals) if vals else None

    def _max(key: str) -> Optional[float]:
        vals = [float(s[key]) for s in samples if s.get(key) is not None]
        return max(vals) if vals else None

    pends = [float(s["broker_pending_count"]) for s in samples if s.get("broker_pending_count") is not None]
    slope = (pends[-1] - pends[0]) / max(len(pends) - 1, 1) if len(pends) >= 2 else 0.0
    cons_lat = _max("consumer_latency_p99_ms")
    proc_lat = _max("processor_latency_p99_ms")
    return {
        "feature_version": "twin-feat-v1.0",
        "window_start": samples[0]["observation_timestamp"],
        "window_end": samples[-1]["observation_timestamp"],
        "sample_count": len(samples),
        "values": {
            "producer_gen_rate": _avg("producer_throughput_rps"),
            "validator_invalid_rate": _avg("validator_error_rate"),
            "broker_dead_letter_rate": _avg("broker_dead_letter_count"),
            "broker_pending_count__mean": _avg("broker_pending_count"),
            "broker_pending_count__slope": slope,
            "consumer_latency_p99_ms__max": cons_lat,
            "validator_error_rate__mean": _avg("validator_error_rate"),
            "processor_latency_p99_ms__max": proc_lat,
            "processor_to_consumer_latency_ratio": (proc_lat / cons_lat) if (proc_lat is not None and cons_lat and cons_lat > 0) else None,
            "unhealthy_service_count__mean": _avg("unhealthy_service_count"),
        },
        "coverage": coverage,
    }
