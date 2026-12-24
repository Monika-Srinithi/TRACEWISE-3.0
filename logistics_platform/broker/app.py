"""Persistent Event Broker microservice (SQLite WAL stream store with modular backend)."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException, Query, Request
from pydantic import BaseModel

from logistics_platform.common.config import PlatformConfig
from logistics_platform.common.fault_hooks import FaultHookState, create_fault_control_router
from logistics_platform.common.schemas import (
    BrokerMessage,
    BrokerPublishRequest,
    HealthResponse,
    utc_now_iso,
)
from logistics_platform.common.telemetry import (
    DistributedTracer,
    MetricsRecorder,
    StructuredLogger,
    TelemetryShipper,
    parse_traceparent,
)


class AckRequest(BaseModel):
    message_id: int
    dead_letter: bool = False
    reason: Optional[str] = None


class SQLiteStreamStore:
    """Persistent multi-process-safe stream store backed by SQLite WAL."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_db()
        self._prev_pending: Optional[int] = None
        self._prev_ts: Optional[float] = None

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
                CREATE TABLE IF NOT EXISTS stream_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    stream TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    trace_id TEXT,
                    request_id TEXT,
                    published_at TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'PENDING',
                    delivered_at TEXT,
                    acked_at TEXT,
                    error_reason TEXT
                );
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_stream_status ON stream_messages (stream, status, id);"
            )
            conn.commit()

    def publish(
        self,
        stream: str,
        payload: Dict[str, Any],
        trace_id: Optional[str] = None,
        request_id: Optional[str] = None,
    ) -> BrokerMessage:
        now = utc_now_iso()
        payload_json = json.dumps(payload, separators=(",", ":"))
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO stream_messages (stream, payload_json, trace_id, request_id, published_at, status)
                VALUES (?, ?, ?, ?, ?, 'PENDING')
                """,
                (stream, payload_json, trace_id, request_id, now),
            )
            msg_id = int(cur.lastrowid)
            conn.commit()
        return BrokerMessage(
            message_id=msg_id,
            stream=stream,
            payload=payload,
            trace_id=trace_id,
            request_id=request_id,
            published_at=now,
            status="PENDING",
        )

    def consume(self, stream: str, batch_size: int = 10, visibility_delay_sec: float = 0.0) -> List[BrokerMessage]:
        now = utc_now_iso()
        cutoff_iso = (
            (datetime.now(timezone.utc) - timedelta(seconds=visibility_delay_sec))
            .isoformat()
            .replace("+00:00", "Z")
            if visibility_delay_sec > 0
            else None
        )
        with self._lock, self._connect() as conn:
            if cutoff_iso:
                rows = conn.execute(
                    """
                    SELECT id, stream, payload_json, trace_id, request_id, published_at
                    FROM stream_messages
                    WHERE stream = ? AND status = 'PENDING' AND published_at <= ?
                    ORDER BY id ASC
                    LIMIT ?
                    """,
                    (stream, cutoff_iso, batch_size),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT id, stream, payload_json, trace_id, request_id, published_at
                    FROM stream_messages
                    WHERE stream = ? AND status = 'PENDING'
                    ORDER BY id ASC
                    LIMIT ?
                    """,
                    (stream, batch_size),
                ).fetchall()
            if not rows:
                return []
            ids = [r["id"] for r in rows]
            placeholders = ",".join("?" for _ in ids)
            conn.execute(
                f"UPDATE stream_messages SET status = 'IN_FLIGHT', delivered_at = ? WHERE id IN ({placeholders})",
                [now, *ids],
            )
            conn.commit()

        return [
            BrokerMessage(
                message_id=int(r["id"]),
                stream=r["stream"],
                payload=json.loads(r["payload_json"]),
                trace_id=r["trace_id"],
                request_id=r["request_id"],
                published_at=r["published_at"],
                status="IN_FLIGHT",
            )
            for r in rows
        ]

    def ack(self, stream: str, message_id: int, dead_letter: bool = False, reason: Optional[str] = None) -> bool:
        now = utc_now_iso()
        target_status = "DEAD_LETTER" if dead_letter else "ACKED"
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                """
                UPDATE stream_messages
                SET status = ?, acked_at = ?, error_reason = ?
                WHERE id = ? AND stream = ?
                """,
                (target_status, now, reason, message_id, stream),
            )
            conn.commit()
            return cur.rowcount > 0

    def stream_metrics(self, stream: str) -> Dict[str, Any]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT status, COUNT(*) as cnt
                FROM stream_messages
                WHERE stream = ?
                GROUP BY status
                """,
                (stream,),
            ).fetchall()
        counts = {r["status"]: int(r["cnt"]) for r in rows}
        pending = counts.get("PENDING", 0)
        in_flight = counts.get("IN_FLIGHT", 0)
        acked = counts.get("ACKED", 0)
        dead_letter = counts.get("DEAD_LETTER", 0)
        total = pending + in_flight + acked + dead_letter

        now = time.monotonic()
        growth_rate = 0.0
        if self._prev_pending is not None and self._prev_ts is not None:
            dt = now - self._prev_ts
            if dt > 0.05:
                growth_rate = round((pending - self._prev_pending) / dt, 4)
        self._prev_pending = pending
        self._prev_ts = now

        return {
            "stream": stream,
            "pending_count": pending,
            "in_flight_count": in_flight,
            "acked_count": acked,
            "dead_letter_count": dead_letter,
            "total_published": total,
            "queue_backlog": pending + in_flight,
            "queue_growth_rate": growth_rate,
        }


def create_app(config: Optional[PlatformConfig] = None) -> FastAPI:
    cfg = config or PlatformConfig.from_env()
    store = SQLiteStreamStore(cfg.broker_db_path)
    metrics = MetricsRecorder("broker")
    shipper = TelemetryShipper(cfg.telemetry_url)
    logger = StructuredLogger("broker", cfg.data_dir / "logs", shipper=shipper)
    tracer = DistributedTracer("broker", shipper=shipper)
    fault_state = FaultHookState("broker")

    app = FastAPI(title="TRACEWISE Event Broker", version=cfg.deployment_version)
    app.include_router(create_fault_control_router(fault_state))
    app.state.fault_state = fault_state
    app.state.store = store
    app.state.metrics = metrics
    app.state.config = cfg

    @app.get("/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        sm = store.stream_metrics(cfg.stream_name)
        return HealthResponse(
            service="broker",
            status="healthy",
            version=cfg.deployment_version,
            details={"queue_backlog": sm["queue_backlog"]},
        )

    @app.get("/metrics")
    def get_metrics() -> Dict[str, Any]:
        sm = store.stream_metrics(cfg.stream_name)
        for k, v in sm.items():
            metrics.set_extra(k, v)
        return metrics.snapshot().model_dump()

    @app.post("/streams/{stream}/publish", response_model=BrokerMessage)
    def publish(stream: str, req: BrokerPublishRequest, request: Request) -> BrokerMessage:
        t0 = time.perf_counter()
        tid, parent_sid = parse_traceparent(request.headers.get("traceparent"))
        trace_id = req.trace_id or tid
        is_err = False
        try:
            with tracer.start_span(
                "broker.publish",
                trace_id=trace_id,
                parent_span_id=parent_sid,
                attributes={"stream": stream, "event_id": req.event.get("event_id")},
            ) as (active_tid, sid, _):
                msg = store.publish(stream, req.event, trace_id=active_tid, request_id=req.request_id)
                logger.log(
                    "INFO",
                    f"Published event {req.event.get('event_id')} to stream {stream}",
                    event_id=req.event.get("event_id"),
                    shipment_id=req.event.get("shipment_id"),
                    request_id=req.request_id,
                    trace_id=active_tid,
                    span_id=sid,
                )
                return msg
        except Exception:
            is_err = True
            raise
        finally:
            metrics.record((time.perf_counter() - t0) * 1000.0, is_error=is_err)

    @app.post("/streams/{stream}/consume", response_model=List[BrokerMessage])
    def consume(stream: str, batch_size: int = Query(default=10, ge=1, le=100)) -> List[BrokerMessage]:
        t0 = time.perf_counter()
        is_err = False
        try:
            vis_delay = fault_state.visibility_delay_sec if fault_state.active else 0.0
            return store.consume(stream, batch_size=batch_size, visibility_delay_sec=vis_delay)
        except Exception:
            is_err = True
            raise
        finally:
            metrics.record((time.perf_counter() - t0) * 1000.0, is_error=is_err)

    @app.post("/streams/{stream}/ack")
    def ack(stream: str, req: AckRequest) -> Dict[str, Any]:
        t0 = time.perf_counter()
        ok = store.ack(stream, req.message_id, dead_letter=req.dead_letter, reason=req.reason)
        metrics.record((time.perf_counter() - t0) * 1000.0, is_error=not ok)
        if not ok:
            raise HTTPException(status_code=404, detail=f"Message {req.message_id} not found in {stream}")
        return {"acked": True, "message_id": req.message_id, "dead_letter": req.dead_letter}

    @app.get("/streams/{stream}/metrics")
    def stream_metrics(stream: str) -> Dict[str, Any]:
        return store.stream_metrics(stream)

    return app


app = create_app()
