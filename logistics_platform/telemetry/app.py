"""Telemetry Collector & Aggregator: collects metrics, structured logs, traces, and service health."""

from __future__ import annotations

import asyncio
import json
import os
import sqlite3
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx
from fastapi import FastAPI, Query

from logistics_platform.common.config import PlatformConfig
from logistics_platform.common.schemas import (
    HealthResponse,
    StructuredLogEntry,
    TraceSpanRecord,
    utc_now_iso,
)


class TelemetryStore:
    """Persistent SQLite WAL store for platform metrics, logs, traces, and service health."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=10.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS metric_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    service TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                );
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS structured_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_timestamp TEXT NOT NULL,
                    observation_timestamp TEXT NOT NULL,
                    service TEXT NOT NULL,
                    level TEXT NOT NULL,
                    message TEXT NOT NULL,
                    event_id TEXT,
                    shipment_id TEXT,
                    request_id TEXT,
                    trace_id TEXT,
                    span_id TEXT,
                    extra_json TEXT NOT NULL
                );
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS trace_spans (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    trace_id TEXT NOT NULL,
                    span_id TEXT NOT NULL,
                    parent_span_id TEXT,
                    service TEXT NOT NULL,
                    operation TEXT NOT NULL,
                    start_timestamp TEXT NOT NULL,
                    end_timestamp TEXT NOT NULL,
                    duration_ms REAL NOT NULL,
                    status TEXT NOT NULL,
                    attributes_json TEXT NOT NULL
                );
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_logs_trace ON structured_logs (trace_id);")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_spans_trace ON trace_spans (trace_id);")
            conn.commit()

    def insert_metric(self, service: str, timestamp: str, payload: Dict[str, Any]) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO metric_snapshots (service, timestamp, payload_json) VALUES (?, ?, ?)",
                (service, timestamp, json.dumps(payload, separators=(",", ":"))),
            )
            conn.commit()

    def insert_log(self, entry: StructuredLogEntry) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO structured_logs (
                    source_timestamp, observation_timestamp, service, level, message,
                    event_id, shipment_id, request_id, trace_id, span_id, extra_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    entry.source_timestamp,
                    entry.observation_timestamp,
                    entry.service,
                    entry.level,
                    entry.message,
                    entry.event_id,
                    entry.shipment_id,
                    entry.request_id,
                    entry.trace_id,
                    entry.span_id,
                    json.dumps(entry.extra, separators=(",", ":")),
                ),
            )
            conn.commit()

    def insert_span(self, span: TraceSpanRecord) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO trace_spans (
                    trace_id, span_id, parent_span_id, service, operation,
                    start_timestamp, end_timestamp, duration_ms, status, attributes_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    span.trace_id,
                    span.span_id,
                    span.parent_span_id,
                    span.service,
                    span.operation,
                    span.start_timestamp,
                    span.end_timestamp,
                    span.duration_ms,
                    span.status,
                    json.dumps(span.attributes, separators=(",", ":")),
                ),
            )
            conn.commit()

    def query_logs(
        self,
        service: Optional[str] = None,
        trace_id: Optional[str] = None,
        event_id: Optional[str] = None,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        clauses: List[str] = []
        params: List[Any] = []
        if service:
            clauses.append("service = ?")
            params.append(service)
        if trace_id:
            clauses.append("trace_id = ?")
            params.append(trace_id)
        if event_id:
            clauses.append("event_id = ?")
            params.append(event_id)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(limit)
        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM structured_logs {where} ORDER BY id DESC LIMIT ?",
                params,
            ).fetchall()
        return [
            {
                "source_timestamp": r["source_timestamp"],
                "observation_timestamp": r["observation_timestamp"],
                "service": r["service"],
                "level": r["level"],
                "message": r["message"],
                "event_id": r["event_id"],
                "shipment_id": r["shipment_id"],
                "request_id": r["request_id"],
                "trace_id": r["trace_id"],
                "span_id": r["span_id"],
                "extra": json.loads(r["extra_json"]),
            }
            for r in rows
        ]

    def query_traces(self, trace_id: Optional[str] = None, limit: int = 100) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            if trace_id:
                rows = conn.execute(
                    "SELECT * FROM trace_spans WHERE trace_id = ? ORDER BY id ASC LIMIT ?",
                    (trace_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM trace_spans ORDER BY id DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        return [
            {
                "trace_id": r["trace_id"],
                "span_id": r["span_id"],
                "parent_span_id": r["parent_span_id"],
                "service": r["service"],
                "operation": r["operation"],
                "start_timestamp": r["start_timestamp"],
                "end_timestamp": r["end_timestamp"],
                "duration_ms": r["duration_ms"],
                "status": r["status"],
                "attributes": json.loads(r["attributes_json"]),
            }
            for r in rows
        ]


def create_app(config: Optional[PlatformConfig] = None) -> FastAPI:
    cfg = config or PlatformConfig.from_env()
    store = TelemetryStore(cfg.telemetry_db_path)

    service_urls = {
        "producer": cfg.producer_url.rstrip("/"),
        "broker": cfg.broker_url.rstrip("/"),
        "consumer": cfg.consumer_url.rstrip("/"),
        "schema_validator": cfg.validator_url.rstrip("/"),
        "processor": cfg.processor_url.rstrip("/"),
    }

    async def scrape_once(app: FastAPI) -> Dict[str, Any]:
        client: httpx.AsyncClient = app.state.http_client
        health_map: Dict[str, Any] = {}
        metrics_map: Dict[str, Any] = {}

        for name, base in service_urls.items():
            t0 = time.perf_counter()
            try:
                h_resp = await client.get(f"{base}/health")
                lat_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                h_ok = h_resp.status_code == 200
                health_map[name] = {
                    "status": "UP" if h_ok else "DEGRADED",
                    "http_status": h_resp.status_code,
                    "probe_latency_ms": lat_ms,
                    "checked_at": utc_now_iso(),
                    "details": h_resp.json() if h_ok else {},
                }
            except Exception as exc:
                health_map[name] = {
                    "status": "DOWN",
                    "probe_latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
                    "checked_at": utc_now_iso(),
                    "error": str(exc),
                }
                continue

            try:
                m_resp = await client.get(f"{base}/metrics")
                if m_resp.status_code == 200:
                    m_data = m_resp.json()
                    metrics_map[name] = m_data
                    store.insert_metric(name, m_data.get("timestamp", utc_now_iso()), m_data)
            except Exception:
                pass

        app.state.latest_health = health_map
        app.state.latest_metrics = metrics_map
        app.state.last_scrape_at = utc_now_iso()
        return {"health": health_map, "metrics": metrics_map}

    async def _scrape_loop(app: FastAPI) -> None:
        while app.state.scraping:
            try:
                await scrape_once(app)
            except asyncio.CancelledError:
                break
            except Exception:
                pass
            await asyncio.sleep(cfg.telemetry_scrape_interval_sec)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.http_client = httpx.AsyncClient(
            timeout=httpx.Timeout(connect=0.5, read=1.5, write=1.0, pool=1.0)
        )
        auto_scrape = os.getenv("TW_AUTO_SCRAPE", "1") == "1"
        app.state.scraping = auto_scrape
        app.state.scrape_task = asyncio.create_task(_scrape_loop(app)) if auto_scrape else None
        try:
            yield
        finally:
            app.state.scraping = False
            if app.state.scrape_task:
                app.state.scrape_task.cancel()
                try:
                    await app.state.scrape_task
                except asyncio.CancelledError:
                    pass
            await app.state.http_client.aclose()

    app = FastAPI(title="TRACEWISE Telemetry Collector", version=cfg.deployment_version, lifespan=lifespan)
    app.state.store = store
    app.state.latest_health = {}
    app.state.latest_metrics = {}
    app.state.last_scrape_at = None
    app.state.scraping = False
    app.state.scrape_task = None

    @app.get("/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        return HealthResponse(
            service="telemetry",
            status="healthy",
            version=cfg.deployment_version,
            details={"last_scrape_at": app.state.last_scrape_at},
        )

    @app.post("/ingest/log")
    def ingest_log(entry: StructuredLogEntry) -> Dict[str, bool]:
        store.insert_log(entry)
        return {"accepted": True}

    @app.post("/ingest/trace")
    def ingest_trace(span: TraceSpanRecord) -> Dict[str, bool]:
        store.insert_span(span)
        return {"accepted": True}

    @app.post("/ingest/metric")
    def ingest_metric(payload: Dict[str, Any]) -> Dict[str, bool]:
        store.insert_metric(
            str(payload.get("service", "unknown")),
            str(payload.get("timestamp", utc_now_iso())),
            payload,
        )
        return {"accepted": True}

    @app.post("/scrape-now")
    async def scrape_now() -> Dict[str, Any]:
        return await scrape_once(app)

    @app.get("/services/health")
    def services_health() -> Dict[str, Any]:
        return {"checked_at": app.state.last_scrape_at, "services": app.state.latest_health}

    @app.get("/snapshot")
    async def snapshot(refresh: bool = Query(default=False)) -> Dict[str, Any]:
        if refresh or not app.state.latest_metrics:
            await scrape_once(app)
        return {
            "observation_timestamp": utc_now_iso(),
            "last_scrape_at": app.state.last_scrape_at,
            "deployment_version": cfg.deployment_version,
            "schema_version": cfg.schema_version,
            "services_health": app.state.latest_health,
            "services_metrics": app.state.latest_metrics,
        }

    @app.get("/logs")
    def get_logs(
        service: Optional[str] = None,
        trace_id: Optional[str] = None,
        event_id: Optional[str] = None,
        limit: int = Query(default=100, ge=1, le=500),
    ) -> List[Dict[str, Any]]:
        return store.query_logs(service=service, trace_id=trace_id, event_id=event_id, limit=limit)

    @app.get("/traces")
    def get_traces(trace_id: Optional[str] = None, limit: int = Query(default=100, ge=1, le=500)) -> List[Dict[str, Any]]:
        return store.query_traces(trace_id=trace_id, limit=limit)

    return app


app = create_app()
