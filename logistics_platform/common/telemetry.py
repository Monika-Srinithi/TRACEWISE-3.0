"""Real operational telemetry, structured JSON logging, and OpenTelemetry trace correlation."""

from __future__ import annotations

import json
import math
import os
import threading
import time
from collections import deque
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Deque, Dict, Iterator, List, Optional, Tuple
from uuid import uuid4

import httpx
from opentelemetry import trace
from opentelemetry.trace import SpanContext, TraceFlags

from logistics_platform.common.schemas import (
    ServiceMetrics,
    StructuredLogEntry,
    TraceSpanRecord,
    utc_now_iso,
)


def _percentile(sorted_vals: List[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    k = (len(sorted_vals) - 1) * (pct / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return sorted_vals[int(k)]
    return sorted_vals[f] * (c - k) + sorted_vals[c] * (k - f)


class MetricsRecorder:
    """Thread-safe sliding-window operational metrics tracker for a microservice."""

    def __init__(self, service_name: str, window_sec: Optional[float] = None, max_samples: int = 2000) -> None:
        self.service_name = service_name
        self.window_sec = window_sec if window_sec is not None else float(os.getenv("TW_METRICS_WINDOW_SEC", "30.0"))
        self._lock = threading.Lock()
        self._total_requests = 0
        self._total_errors = 0
        self._samples: Deque[Tuple[float, float, bool]] = deque(maxlen=max_samples)
        self._prev_rps: Optional[float] = None
        self._prev_rps_ts: Optional[float] = None
        self._extra: Dict[str, Any] = {}

    def record(self, latency_ms: float, is_error: bool = False) -> None:
        now = time.monotonic()
        with self._lock:
            self._total_requests += 1
            if is_error:
                self._total_errors += 1
            self._samples.append((now, latency_ms, is_error))

    def set_extra(self, key: str, value: Any) -> None:
        with self._lock:
            self._extra[key] = value

    def snapshot(self) -> ServiceMetrics:
        now = time.monotonic()
        cutoff = now - self.window_sec
        with self._lock:
            while self._samples and self._samples[0][0] < cutoff:
                self._samples.popleft()

            recent = list(self._samples)
            latencies = sorted(s[1] for s in recent)
            recent_errors = sum(1 for s in recent if s[2])
            count = len(recent)
            rps = count / self.window_sec if self.window_sec > 0 else 0.0

            rate_of_change = 0.0
            if self._prev_rps is not None and self._prev_rps_ts is not None:
                dt = now - self._prev_rps_ts
                if dt > 0.05:
                    rate_of_change = (rps - self._prev_rps) / dt
            self._prev_rps = rps
            self._prev_rps_ts = now

            avg_lat = sum(latencies) / count if count else 0.0
            ma_lat = sum(s[1] for s in recent[-20:]) / min(count, 20) if count else 0.0
            err_rate = (recent_errors / count) if count else 0.0

            return ServiceMetrics(
                service=self.service_name,
                request_count=self._total_requests,
                error_count=self._total_errors,
                error_rate=round(err_rate, 4),
                throughput_rps=round(rps, 4),
                throughput_rate_of_change=round(rate_of_change, 4),
                latency_avg_ms=round(avg_lat, 3),
                latency_moving_avg_ms=round(ma_lat, 3),
                latency_p50_ms=round(_percentile(latencies, 50), 3),
                latency_p95_ms=round(_percentile(latencies, 95), 3),
                latency_p99_ms=round(_percentile(latencies, 99), 3),
                extra=dict(self._extra),
            )


class TelemetryShipper:
    """Best-effort non-blocking HTTP shipper for logs and trace spans to the Telemetry service."""

    def __init__(self, telemetry_url: Optional[str]) -> None:
        self.telemetry_url = telemetry_url.rstrip("/") if telemetry_url else None
        self._client = httpx.Client(timeout=0.5) if self.telemetry_url else None

    def ship_log(self, entry: StructuredLogEntry) -> None:
        if not self._client or not self.telemetry_url:
            return
        try:
            self._client.post(f"{self.telemetry_url}/ingest/log", json=entry.model_dump())
        except Exception:
            pass

    def ship_span(self, span: TraceSpanRecord) -> None:
        if not self._client or not self.telemetry_url:
            return
        try:
            self._client.post(f"{self.telemetry_url}/ingest/trace", json=span.model_dump())
        except Exception:
            pass


class StructuredLogger:
    """Structured JSON logger writing to disk and shipping to Telemetry."""

    def __init__(
        self,
        service_name: str,
        log_dir: Path,
        shipper: Optional[TelemetryShipper] = None,
    ) -> None:
        self.service_name = service_name
        self.log_dir = log_dir
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.log_file = self.log_dir / f"{service_name}.jsonl"
        self.shipper = shipper
        self._lock = threading.Lock()

    def log(
        self,
        level: str,
        message: str,
        *,
        event_id: Optional[str] = None,
        shipment_id: Optional[str] = None,
        request_id: Optional[str] = None,
        trace_id: Optional[str] = None,
        span_id: Optional[str] = None,
        extra: Optional[Dict[str, Any]] = None,
    ) -> StructuredLogEntry:
        entry = StructuredLogEntry(
            source_timestamp=utc_now_iso(),
            observation_timestamp=utc_now_iso(),
            service=self.service_name,
            level=level.upper(),
            message=message,
            event_id=event_id,
            shipment_id=shipment_id,
            request_id=request_id,
            trace_id=trace_id,
            span_id=span_id,
            extra=extra or {},
        )
        line = json.dumps(entry.model_dump(), separators=(",", ":"))
        with self._lock:
            with self.log_file.open("a", encoding="utf-8") as f:
                f.write(line + "\n")
        if self.shipper:
            self.shipper.ship_log(entry)
        return entry


def parse_traceparent(header_val: Optional[str]) -> Tuple[str, Optional[str]]:
    """Parse W3C traceparent header (`00-<trace_id>-<span_id>-<flags>`)."""
    if header_val:
        parts = header_val.strip().split("-")
        if len(parts) == 4 and len(parts[1]) == 32 and len(parts[2]) == 16:
            return parts[1], parts[2]
    return uuid4().hex, None


def format_traceparent(trace_id: str, span_id: str) -> str:
    """Format a W3C traceparent header."""
    return f"00-{trace_id}-{span_id}-01"


class DistributedTracer:
    """OpenTelemetry-compatible distributed tracer with W3C traceparent propagation."""

    def __init__(self, service_name: str, shipper: Optional[TelemetryShipper] = None) -> None:
        self.service_name = service_name
        self.shipper = shipper
        self._otel_tracer = trace.get_tracer(service_name)

    @contextmanager
    def start_span(
        self,
        operation: str,
        *,
        trace_id: Optional[str] = None,
        parent_span_id: Optional[str] = None,
        attributes: Optional[Dict[str, Any]] = None,
    ) -> Iterator[Tuple[str, str, Dict[str, str]]]:
        tid = trace_id or uuid4().hex
        sid = uuid4().hex[:16]
        start_iso = utc_now_iso()
        start_perf = time.perf_counter()
        status = "OK"

        # Bind OpenTelemetry SpanContext for standard OTel API interoperability
        try:
            ctx = SpanContext(
                trace_id=int(tid, 16),
                span_id=int(sid, 16),
                is_remote=False,
                trace_flags=TraceFlags(0x01),
            )
            non_recording = trace.NonRecordingSpan(ctx)
            with trace.use_span(non_recording, end_on_exit=False):
                headers = {"traceparent": format_traceparent(tid, sid)}
                yield tid, sid, headers
        except Exception:
            status = "ERROR"
            raise
        finally:
            duration_ms = round((time.perf_counter() - start_perf) * 1000.0, 3)
            end_iso = utc_now_iso()
            if self.shipper:
                self.shipper.ship_span(
                    TraceSpanRecord(
                        trace_id=tid,
                        span_id=sid,
                        parent_span_id=parent_span_id,
                        service=self.service_name,
                        operation=operation,
                        start_timestamp=start_iso,
                        end_timestamp=end_iso,
                        duration_ms=duration_ms,
                        status=status,
                        attributes=attributes or {},
                    )
                )
