"""Operational Processing microservice backed by SQLAlchemy (SQLite WAL / PostgreSQL)."""

from __future__ import annotations

import json
import time
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException, Request
from sqlalchemy import Column, Float, Integer, String, Text, create_engine, event, func
from sqlalchemy.orm import declarative_base, sessionmaker

from logistics_platform.common.config import PlatformConfig
from logistics_platform.common.fault_hooks import FaultHookState, create_fault_control_router
from logistics_platform.common.schemas import (
    HealthResponse,
    ProcessResponse,
    ShipmentEvent,
    utc_now_iso,
)
from logistics_platform.common.telemetry import (
    DistributedTracer,
    MetricsRecorder,
    StructuredLogger,
    TelemetryShipper,
    parse_traceparent,
)

Base = declarative_base()


class ShipmentRecord(Base):
    __tablename__ = "shipments"

    shipment_id = Column(String(64), primary_key=True)
    hub_id = Column(String(64), nullable=False)
    current_status = Column(String(32), nullable=False)
    weight_kg = Column(Float, nullable=False, default=1.0)
    last_event_id = Column(String(64), nullable=False)
    updated_at = Column(String(64), nullable=False)


class ProcessingEventRecord(Base):
    __tablename__ = "processing_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    event_id = Column(String(64), nullable=False, unique=True)
    shipment_id = Column(String(64), nullable=False, index=True)
    hub_id = Column(String(64), nullable=False)
    status = Column(String(32), nullable=False)
    event_type = Column(String(64), nullable=False)
    source_timestamp = Column(String(64), nullable=False)
    processed_at = Column(String(64), nullable=False)
    processing_latency_ms = Column(Float, nullable=False)
    trace_id = Column(String(64), nullable=True)
    metadata_json = Column(Text, nullable=False, default="{}")


def build_engine(database_url: str):
    connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
    engine = create_engine(database_url, connect_args=connect_args, future=True)
    if database_url.startswith("sqlite"):
        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_conn, _connection_record):
            cursor = dbapi_conn.cursor()
            cursor.execute("PRAGMA journal_mode=WAL;")
            cursor.execute("PRAGMA synchronous=NORMAL;")
            cursor.close()
    Base.metadata.create_all(engine)
    return engine


def create_app(config: Optional[PlatformConfig] = None) -> FastAPI:
    cfg = config or PlatformConfig.from_env()
    engine = build_engine(cfg.database_url)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    metrics = MetricsRecorder("processor")
    shipper = TelemetryShipper(cfg.telemetry_url)
    logger = StructuredLogger("processor", cfg.data_dir / "logs", shipper=shipper)
    tracer = DistributedTracer("processor", shipper=shipper)
    fault_state = FaultHookState("processor")

    app = FastAPI(title="TRACEWISE Operational Processor", version=cfg.deployment_version)
    app.include_router(create_fault_control_router(fault_state))
    app.state.fault_state = fault_state
    app.state.engine = engine
    app.state.SessionLocal = SessionLocal
    app.state.metrics = metrics
    app.state.db_latencies: List[float] = []

    @app.get("/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        try:
            with SessionLocal() as db:
                total_shipments = db.query(func.count(ShipmentRecord.shipment_id)).scalar() or 0
            return HealthResponse(
                service="processor",
                status="healthy",
                version=cfg.deployment_version,
                details={"db_connected": True, "total_shipments": total_shipments},
            )
        except Exception as exc:
            raise HTTPException(status_code=503, detail=f"DB unhealthy: {exc}") from exc

    @app.get("/metrics")
    def get_metrics() -> Dict[str, Any]:
        with SessionLocal() as db:
            total_shipments = db.query(func.count(ShipmentRecord.shipment_id)).scalar() or 0
            total_events = db.query(func.count(ProcessingEventRecord.id)).scalar() or 0
        avg_db_lat = (
            round(sum(app.state.db_latencies[-100:]) / len(app.state.db_latencies[-100:]), 3)
            if app.state.db_latencies
            else 0.0
        )
        metrics.set_extra("total_shipments", total_shipments)
        metrics.set_extra("total_processed_events", total_events)
        metrics.set_extra("db_latency_avg_ms", avg_db_lat)
        return metrics.snapshot().model_dump()

    @app.post("/process", response_model=ProcessResponse)
    def process_event(evt: ShipmentEvent, request: Request) -> ProcessResponse:
        t0 = time.perf_counter()
        tid, parent_sid = parse_traceparent(request.headers.get("traceparent"))
        req_id = request.headers.get("x-request-id")
        is_err = False
        try:
            with tracer.start_span(
                "processor.process_event",
                trace_id=tid,
                parent_span_id=parent_sid,
                attributes={"event_id": evt.event_id, "shipment_id": evt.shipment_id},
            ) as (active_tid, sid, _):
                now = utc_now_iso()
                fault_state.sleep_delay_sync()
                db_t0 = time.perf_counter()
                with SessionLocal() as db:
                    existing = db.get(ShipmentRecord, evt.shipment_id)
                    if existing is None:
                        existing = ShipmentRecord(
                            shipment_id=evt.shipment_id,
                            hub_id=evt.hub_id,
                            current_status=evt.status,
                            weight_kg=evt.weight_kg,
                            last_event_id=evt.event_id,
                            updated_at=now,
                        )
                        db.add(existing)
                    else:
                        existing.hub_id = evt.hub_id
                        existing.current_status = evt.status
                        existing.weight_kg = evt.weight_kg
                        existing.last_event_id = evt.event_id
                        existing.updated_at = now

                    dup = (
                        db.query(ProcessingEventRecord)
                        .filter(ProcessingEventRecord.event_id == evt.event_id)
                        .first()
                    )
                    proc_ms = round((time.perf_counter() - t0) * 1000.0, 3)
                    if dup is None:
                        db.add(
                            ProcessingEventRecord(
                                event_id=evt.event_id,
                                shipment_id=evt.shipment_id,
                                hub_id=evt.hub_id,
                                status=evt.status,
                                event_type=evt.event_type,
                                source_timestamp=evt.timestamp,
                                processed_at=now,
                                processing_latency_ms=proc_ms,
                                trace_id=active_tid,
                                metadata_json=json.dumps(evt.metadata),
                            )
                        )
                    db.commit()

                db_ms = round((time.perf_counter() - db_t0) * 1000.0, 3)
                app.state.db_latencies.append(db_ms)
                if len(app.state.db_latencies) > 500:
                    app.state.db_latencies = app.state.db_latencies[-500:]

                logger.log(
                    "INFO",
                    f"Processed event {evt.event_id} for shipment {evt.shipment_id} ({evt.status})",
                    event_id=evt.event_id,
                    shipment_id=evt.shipment_id,
                    request_id=req_id,
                    trace_id=active_tid,
                    span_id=sid,
                    extra={"db_latency_ms": db_ms},
                )
                return ProcessResponse(
                    processed=True,
                    event_id=evt.event_id,
                    shipment_id=evt.shipment_id,
                    processing_latency_ms=proc_ms,
                    stored_at=now,
                )
        except Exception:
            is_err = True
            raise
        finally:
            metrics.record((time.perf_counter() - t0) * 1000.0, is_error=is_err)

    @app.get("/shipments")
    def list_shipments(limit: int = 50) -> List[Dict[str, Any]]:
        with SessionLocal() as db:
            rows = (
                db.query(ShipmentRecord)
                .order_by(ShipmentRecord.updated_at.desc())
                .limit(limit)
                .all()
            )
            return [
                {
                    "shipment_id": r.shipment_id,
                    "hub_id": r.hub_id,
                    "current_status": r.current_status,
                    "weight_kg": r.weight_kg,
                    "last_event_id": r.last_event_id,
                    "updated_at": r.updated_at,
                }
                for r in rows
            ]

    @app.get("/shipments/{shipment_id}")
    def get_shipment(shipment_id: str) -> Dict[str, Any]:
        with SessionLocal() as db:
            rec = db.get(ShipmentRecord, shipment_id)
            if rec is None:
                raise HTTPException(status_code=404, detail="Shipment not found")
            events = (
                db.query(ProcessingEventRecord)
                .filter(ProcessingEventRecord.shipment_id == shipment_id)
                .order_by(ProcessingEventRecord.id.asc())
                .all()
            )
            return {
                "shipment_id": rec.shipment_id,
                "hub_id": rec.hub_id,
                "current_status": rec.current_status,
                "weight_kg": rec.weight_kg,
                "last_event_id": rec.last_event_id,
                "updated_at": rec.updated_at,
                "events": [
                    {
                        "event_id": e.event_id,
                        "status": e.status,
                        "event_type": e.event_type,
                        "source_timestamp": e.source_timestamp,
                        "processed_at": e.processed_at,
                        "processing_latency_ms": e.processing_latency_ms,
                        "trace_id": e.trace_id,
                    }
                    for e in events
                ],
            }

    return app


app = create_app()
