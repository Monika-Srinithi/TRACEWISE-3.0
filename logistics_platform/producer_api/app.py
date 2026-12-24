"""Shipment Producer API and continuous logistics event generator."""

from __future__ import annotations

import asyncio
import os
import random
import time
from contextlib import asynccontextmanager
from typing import Any, Dict, Optional
from uuid import uuid4

import httpx
from fastapi import FastAPI, HTTPException, Request

from logistics_platform.common.config import PlatformConfig
from logistics_platform.common.fault_hooks import FaultHookState, create_fault_control_router
from logistics_platform.common.schemas import (
    EventType,
    HealthResponse,
    ShipmentEvent,
    ShipmentStatus,
    utc_now_iso,
)
from logistics_platform.common.telemetry import (
    DistributedTracer,
    MetricsRecorder,
    StructuredLogger,
    TelemetryShipper,
    parse_traceparent,
)

HUBS = ["CHENNAI_01", "MUMBAI_02", "DELHI_01", "BENGALURU_01", "HYDERABAD_01", "KOLKATA_01"]
STATUS_PROGRESSION = [
    ShipmentStatus.CREATED.value,
    ShipmentStatus.PICKED_UP.value,
    ShipmentStatus.IN_TRANSIT.value,
    ShipmentStatus.AT_HUB.value,
    ShipmentStatus.OUT_FOR_DELIVERY.value,
    ShipmentStatus.DELIVERED.value,
]


class LogisticsEventGenerator:
    """Generates realistic continuous shipment lifecycle events."""

    def __init__(self, seed: int = 42) -> None:
        self._rng = random.Random(seed)
        self._counter = 1000
        self._active_shipments: Dict[str, int] = {}

    def next_event(self) -> ShipmentEvent:
        self._counter += 1
        if not self._active_shipments or (len(self._active_shipments) < 25 and self._rng.random() < 0.35):
            shp_id = f"SHP_{5000 + self._counter}"
            stage_idx = 0
            evt_type = EventType.SHIPMENT_CREATED.value
        else:
            shp_id = self._rng.choice(list(self._active_shipments.keys()))
            stage_idx = min(self._active_shipments[shp_id] + 1, len(STATUS_PROGRESSION) - 1)
            evt_type = (
                EventType.PACKAGE_SCANNED.value
                if stage_idx in (1, 3)
                else EventType.STATUS_UPDATED.value
            )

        status = STATUS_PROGRESSION[stage_idx]
        if stage_idx >= len(STATUS_PROGRESSION) - 1:
            self._active_shipments.pop(shp_id, None)
        else:
            self._active_shipments[shp_id] = stage_idx

        return ShipmentEvent(
            event_id=f"EVT_{self._counter}",
            shipment_id=shp_id,
            hub_id=self._rng.choice(HUBS),
            status=status,
            event_type=evt_type,
            timestamp=utc_now_iso(),
            weight_kg=round(self._rng.uniform(0.5, 28.0), 2),
            schema_version="1.0",
            metadata={"source": "continuous_generator"},
        )


def create_app(config: Optional[PlatformConfig] = None) -> FastAPI:
    cfg = config or PlatformConfig.from_env()
    metrics = MetricsRecorder("producer")
    shipper = TelemetryShipper(cfg.telemetry_url)
    logger = StructuredLogger("producer", cfg.data_dir / "logs", shipper=shipper)
    tracer = DistributedTracer("producer", shipper=shipper)
    generator = LogisticsEventGenerator()
    fault_state = FaultHookState("producer")

    async def _publish_to_broker(
        client: httpx.AsyncClient,
        payload: Dict[str, Any],
        trace_id: Optional[str] = None,
        parent_span_id: Optional[str] = None,
        request_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        req_id = request_id or f"REQ_{uuid4().hex[:10].upper()}"
        is_err = False
        try:
            with tracer.start_span(
                "producer.publish_event",
                trace_id=trace_id,
                parent_span_id=parent_span_id,
                attributes={"event_id": payload.get("event_id"), "shipment_id": payload.get("shipment_id")},
            ) as (active_tid, sid, headers):
                headers["x-request-id"] = req_id
                resp = await client.post(
                    f"{cfg.broker_url.rstrip('/')}/streams/{cfg.stream_name}/publish",
                    json={"event": payload, "trace_id": active_tid, "request_id": req_id},
                    headers=headers,
                )
                resp.raise_for_status()
                logger.log(
                    "INFO",
                    f"Produced event {payload.get('event_id')}",
                    event_id=payload.get("event_id"),
                    shipment_id=payload.get("shipment_id"),
                    request_id=req_id,
                    trace_id=active_tid,
                    span_id=sid,
                )
                return resp.json()
        except Exception as exc:
            is_err = True
            logger.log(
                "ERROR",
                f"Failed to publish event {payload.get('event_id')}: {exc}",
                event_id=payload.get("event_id"),
                shipment_id=payload.get("shipment_id"),
                request_id=req_id,
                trace_id=trace_id,
            )
            raise
        finally:
            metrics.record((time.perf_counter() - t0) * 1000.0, is_error=is_err)

    async def _generator_loop(app: FastAPI) -> None:
        while app.state.generating:
            try:
                evt = generator.next_event()
                payload = fault_state.maybe_corrupt_event(evt.model_dump())
                await _publish_to_broker(app.state.http_client, payload)
                app.state.generated_count += 1
            except asyncio.CancelledError:
                break
            except Exception:
                pass
            mult = fault_state.interval_multiplier if fault_state.active else 1.0
            extra_s = (fault_state.delay_ms / 1000.0) if fault_state.active else 0.0
            await asyncio.sleep(cfg.generator_interval_sec * mult + extra_s)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.http_client = httpx.AsyncClient(timeout=5.0)
        auto_gen = os.getenv("TW_AUTO_GENERATE", "1") == "1"
        app.state.generating = auto_gen
        app.state.gen_task = asyncio.create_task(_generator_loop(app)) if auto_gen else None
        try:
            yield
        finally:
            app.state.generating = False
            if app.state.gen_task:
                app.state.gen_task.cancel()
                try:
                    await app.state.gen_task
                except asyncio.CancelledError:
                    pass
            await app.state.http_client.aclose()

    app = FastAPI(title="TRACEWISE Shipment Producer API", version=cfg.deployment_version, lifespan=lifespan)
    app.include_router(create_fault_control_router(fault_state))
    app.state.fault_state = fault_state
    app.state.metrics = metrics
    app.state.generated_count = 0
    app.state.generating = False
    app.state.gen_task = None

    @app.get("/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        return HealthResponse(
            service="producer",
            status="healthy",
            version=cfg.deployment_version,
            details={"generating": app.state.generating, "generated_count": app.state.generated_count},
        )

    @app.get("/metrics")
    def get_metrics() -> Dict[str, Any]:
        metrics.set_extra("generated_count", app.state.generated_count)
        metrics.set_extra("generating", app.state.generating)
        return metrics.snapshot().model_dump()

    @app.post("/events")
    async def ingest_event(payload: Dict[str, Any], request: Request) -> Dict[str, Any]:
        tid, parent_sid = parse_traceparent(request.headers.get("traceparent"))
        req_id = request.headers.get("x-request-id")
        try:
            res = await _publish_to_broker(
                app.state.http_client,
                payload,
                trace_id=tid,
                parent_span_id=parent_sid,
                request_id=req_id,
            )
            app.state.generated_count += 1
            return res
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Broker publish failed: {exc}") from exc

    @app.post("/generator/start")
    async def start_generator() -> Dict[str, Any]:
        if not app.state.generating:
            app.state.generating = True
            app.state.gen_task = asyncio.create_task(_generator_loop(app))
        return {"generating": True}

    @app.post("/generator/stop")
    async def stop_generator() -> Dict[str, Any]:
        app.state.generating = False
        if app.state.gen_task:
            app.state.gen_task.cancel()
            app.state.gen_task = None
        return {"generating": False}

    @app.get("/generator/status")
    def generator_status() -> Dict[str, Any]:
        return {"generating": app.state.generating, "generated_count": app.state.generated_count}

    return app


app = create_app()
