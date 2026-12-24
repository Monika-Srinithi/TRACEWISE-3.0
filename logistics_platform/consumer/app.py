"""Shipment Consumer microservice: polls broker, validates schema, and sends to processor."""

from __future__ import annotations

import asyncio
import os
import time
from contextlib import asynccontextmanager
from typing import Any, Dict, Optional
from uuid import uuid4

import httpx
from fastapi import FastAPI

from logistics_platform.common.config import PlatformConfig
from logistics_platform.common.fault_hooks import FaultHookState, create_fault_control_router
from logistics_platform.common.schemas import HealthResponse
from logistics_platform.common.telemetry import (
    DistributedTracer,
    MetricsRecorder,
    StructuredLogger,
    TelemetryShipper,
    format_traceparent,
)


def create_app(config: Optional[PlatformConfig] = None) -> FastAPI:
    cfg = config or PlatformConfig.from_env()
    metrics = MetricsRecorder("consumer")
    shipper = TelemetryShipper(cfg.telemetry_url)
    logger = StructuredLogger("consumer", cfg.data_dir / "logs", shipper=shipper)
    tracer = DistributedTracer("consumer", shipper=shipper)
    fault_state = FaultHookState("consumer")

    async def process_one_batch(app: FastAPI, batch_size: int = 10) -> int:
        client: httpx.AsyncClient = app.state.http_client
        broker_base = cfg.broker_url.rstrip("/")
        validator_base = cfg.validator_url.rstrip("/")
        processor_base = cfg.processor_url.rstrip("/")

        resp = await client.post(
            f"{broker_base}/streams/{cfg.stream_name}/consume",
            params={"batch_size": batch_size},
        )
        resp.raise_for_status()
        messages = resp.json()
        processed_in_batch = 0

        for msg in messages:
            t0 = time.perf_counter()
            payload = msg["payload"]
            event_id = payload.get("event_id")
            shipment_id = payload.get("shipment_id")
            trace_id = msg.get("trace_id") or uuid4().hex
            req_id = msg.get("request_id") or f"REQ_{uuid4().hex[:10].upper()}"
            is_err = False
            try:
                with tracer.start_span(
                    "consumer.handle_message",
                    trace_id=trace_id,
                    attributes={"message_id": msg["message_id"], "event_id": event_id},
                ) as (active_tid, sid, _):
                    headers = {
                        "traceparent": format_traceparent(active_tid, sid),
                        "x-request-id": req_id,
                    }
                    if fault_state.active and fault_state.delay_ms > 0:
                        await asyncio.sleep(fault_state.delay_ms / 1000.0)
                    val_resp = await client.post(f"{validator_base}/validate", json=payload, headers=headers)
                    val_resp.raise_for_status()
                    val_data = val_resp.json()

                    if not val_data.get("valid", False):
                        is_err = True
                        app.state.invalid_count += 1
                        await client.post(
                            f"{broker_base}/streams/{cfg.stream_name}/ack",
                            json={
                                "message_id": msg["message_id"],
                                "dead_letter": True,
                                "reason": "; ".join(val_data.get("errors", [])),
                            },
                        )
                        logger.log(
                            "WARN",
                            f"Dead-lettered invalid event {event_id}",
                            event_id=event_id,
                            shipment_id=shipment_id,
                            request_id=req_id,
                            trace_id=active_tid,
                            span_id=sid,
                        )
                        continue

                    proc_resp = await client.post(f"{processor_base}/process", json=payload, headers=headers)
                    proc_resp.raise_for_status()
                    await client.post(
                        f"{broker_base}/streams/{cfg.stream_name}/ack",
                        json={"message_id": msg["message_id"], "dead_letter": False},
                    )
                    app.state.consumed_count += 1
                    processed_in_batch += 1
                    logger.log(
                        "INFO",
                        f"Consumed and processed event {event_id}",
                        event_id=event_id,
                        shipment_id=shipment_id,
                        request_id=req_id,
                        trace_id=active_tid,
                        span_id=sid,
                    )
            except Exception as exc:
                is_err = True
                app.state.failed_count += 1
                logger.log(
                    "ERROR",
                    f"Consumer failed handling event {event_id}: {exc}",
                    event_id=event_id,
                    shipment_id=shipment_id,
                    request_id=req_id,
                    trace_id=trace_id,
                )
            finally:
                metrics.record((time.perf_counter() - t0) * 1000.0, is_error=is_err)

        return processed_in_batch

    async def _consumer_loop(app: FastAPI) -> None:
        while app.state.running:
            try:
                await process_one_batch(app)
            except asyncio.CancelledError:
                break
            except Exception:
                pass
            await asyncio.sleep(cfg.consumer_poll_interval_sec)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.http_client = httpx.AsyncClient(timeout=5.0)
        auto_consume = os.getenv("TW_AUTO_CONSUME", "1") == "1"
        app.state.running = auto_consume
        app.state.consume_task = asyncio.create_task(_consumer_loop(app)) if auto_consume else None
        try:
            yield
        finally:
            app.state.running = False
            if app.state.consume_task:
                app.state.consume_task.cancel()
                try:
                    await app.state.consume_task
                except asyncio.CancelledError:
                    pass
            await app.state.http_client.aclose()

    app = FastAPI(title="TRACEWISE Shipment Consumer", version=cfg.deployment_version, lifespan=lifespan)
    app.include_router(create_fault_control_router(fault_state))
    app.state.fault_state = fault_state
    app.state.metrics = metrics
    app.state.consumed_count = 0
    app.state.invalid_count = 0
    app.state.failed_count = 0
    app.state.running = False
    app.state.consume_task = None

    @app.get("/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        return HealthResponse(
            service="consumer",
            status="healthy",
            version=cfg.deployment_version,
            details={
                "running": app.state.running,
                "consumed_count": app.state.consumed_count,
                "failed_count": app.state.failed_count,
            },
        )

    @app.get("/metrics")
    def get_metrics() -> Dict[str, Any]:
        metrics.set_extra("consumed_count", app.state.consumed_count)
        metrics.set_extra("invalid_count", app.state.invalid_count)
        metrics.set_extra("failed_count", app.state.failed_count)
        return metrics.snapshot().model_dump()

    @app.get("/consumer/status")
    def consumer_status() -> Dict[str, Any]:
        return {
            "running": app.state.running,
            "consumed_count": app.state.consumed_count,
            "invalid_count": app.state.invalid_count,
            "failed_count": app.state.failed_count,
        }

    @app.post("/consumer/poll-once")
    async def poll_once(batch_size: int = 10) -> Dict[str, Any]:
        count = await process_one_batch(app, batch_size=batch_size)
        return {"processed": count}

    return app


app = create_app()
