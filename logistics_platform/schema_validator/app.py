"""Schema Validation microservice for shipment events."""

from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, Request

from logistics_platform.common.config import PlatformConfig
from logistics_platform.common.schemas import (
    HealthResponse,
    ShipmentStatus,
    ValidationResponse,
)
from logistics_platform.common.telemetry import (
    DistributedTracer,
    MetricsRecorder,
    StructuredLogger,
    TelemetryShipper,
    parse_traceparent,
)

REQUIRED_FIELDS = ("event_id", "shipment_id", "hub_id", "status", "timestamp", "event_type")
SUPPORTED_SCHEMA_VERSIONS = {"1.0"}
VALID_STATUSES = {s.value for s in ShipmentStatus}


def validate_event_payload(payload: Dict[str, Any]) -> ValidationResponse:
    """Validate an event payload against the logistics shipment schema."""
    errors: List[str] = []
    for field in REQUIRED_FIELDS:
        val = payload.get(field)
        if val is None or (isinstance(val, str) and not val.strip()):
            errors.append(f"Missing or empty required field: {field}")

    schema_ver = str(payload.get("schema_version", "1.0"))
    if schema_ver not in SUPPORTED_SCHEMA_VERSIONS:
        errors.append(f"Unsupported schema_version: {schema_ver}")

    status = payload.get("status")
    if status is not None and status not in VALID_STATUSES:
        errors.append(f"Invalid shipment status: {status}")

    weight = payload.get("weight_kg", 1.0)
    try:
        if float(weight) <= 0:
            errors.append("weight_kg must be positive")
    except (TypeError, ValueError):
        errors.append("weight_kg must be numeric")

    return ValidationResponse(
        valid=len(errors) == 0,
        event_id=payload.get("event_id"),
        schema_version=schema_ver,
        errors=errors,
    )


def create_app(config: Optional[PlatformConfig] = None) -> FastAPI:
    cfg = config or PlatformConfig.from_env()
    metrics = MetricsRecorder("schema_validator")
    shipper = TelemetryShipper(cfg.telemetry_url)
    logger = StructuredLogger("schema_validator", cfg.data_dir / "logs", shipper=shipper)
    tracer = DistributedTracer("schema_validator", shipper=shipper)

    app = FastAPI(title="TRACEWISE Schema Validator", version=cfg.deployment_version)
    app.state.metrics = metrics
    app.state.valid_count = 0
    app.state.invalid_count = 0

    @app.get("/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        return HealthResponse(
            service="schema_validator",
            status="healthy",
            version=cfg.deployment_version,
            details={"supported_schema_versions": sorted(SUPPORTED_SCHEMA_VERSIONS)},
        )

    @app.get("/metrics")
    def get_metrics() -> Dict[str, Any]:
        metrics.set_extra("valid_count", app.state.valid_count)
        metrics.set_extra("invalid_count", app.state.invalid_count)
        return metrics.snapshot().model_dump()

    @app.get("/schema/version")
    def schema_version() -> Dict[str, Any]:
        return {"supported_versions": sorted(SUPPORTED_SCHEMA_VERSIONS), "active_version": cfg.schema_version}

    @app.post("/validate", response_model=ValidationResponse)
    def validate(payload: Dict[str, Any], request: Request) -> ValidationResponse:
        t0 = time.perf_counter()
        tid, parent_sid = parse_traceparent(request.headers.get("traceparent"))
        req_id = request.headers.get("x-request-id")
        with tracer.start_span(
            "schema_validator.validate",
            trace_id=tid,
            parent_span_id=parent_sid,
            attributes={"event_id": payload.get("event_id")},
        ) as (active_tid, sid, _):
            result = validate_event_payload(payload)
            if result.valid:
                app.state.valid_count += 1
            else:
                app.state.invalid_count += 1
                logger.log(
                    "WARN",
                    f"Schema validation failed for {result.event_id}: {result.errors}",
                    event_id=result.event_id,
                    shipment_id=payload.get("shipment_id"),
                    request_id=req_id,
                    trace_id=active_tid,
                    span_id=sid,
                )
            metrics.record((time.perf_counter() - t0) * 1000.0, is_error=not result.valid)
            return result

    return app


app = create_app()
