"""Typed Pydantic schemas for events, validation, processing, logs, traces, and metrics."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional
from uuid import uuid4

from pydantic import BaseModel, Field


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format with Z suffix."""
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class ShipmentStatus(str, Enum):
    CREATED = "CREATED"
    PICKED_UP = "PICKED_UP"
    IN_TRANSIT = "IN_TRANSIT"
    AT_HUB = "AT_HUB"
    OUT_FOR_DELIVERY = "OUT_FOR_DELIVERY"
    DELIVERED = "DELIVERED"
    EXCEPTION = "EXCEPTION"


class EventType(str, Enum):
    SHIPMENT_CREATED = "SHIPMENT_CREATED"
    PACKAGE_SCANNED = "PACKAGE_SCANNED"
    STATUS_UPDATED = "STATUS_UPDATED"
    PROCESSING_COMPLETED = "PROCESSING_COMPLETED"


class ShipmentEvent(BaseModel):
    event_id: str = Field(default_factory=lambda: f"EVT_{uuid4().hex[:10].upper()}")
    shipment_id: str
    hub_id: str
    status: str
    event_type: str = EventType.STATUS_UPDATED.value
    timestamp: str = Field(default_factory=utc_now_iso)
    weight_kg: float = 1.0
    schema_version: str = "1.0"
    metadata: Dict[str, Any] = Field(default_factory=dict)


class BrokerPublishRequest(BaseModel):
    event: Dict[str, Any]
    trace_id: Optional[str] = None
    request_id: Optional[str] = None


class BrokerMessage(BaseModel):
    message_id: int
    stream: str
    payload: Dict[str, Any]
    trace_id: Optional[str] = None
    request_id: Optional[str] = None
    published_at: str
    status: str


class ValidationResponse(BaseModel):
    valid: bool
    event_id: Optional[str] = None
    schema_version: str
    errors: List[str] = Field(default_factory=list)
    validated_at: str = Field(default_factory=utc_now_iso)


class ProcessResponse(BaseModel):
    processed: bool
    event_id: str
    shipment_id: str
    processing_latency_ms: float
    stored_at: str = Field(default_factory=utc_now_iso)


class HealthResponse(BaseModel):
    service: str
    status: str
    version: str
    timestamp: str = Field(default_factory=utc_now_iso)
    details: Dict[str, Any] = Field(default_factory=dict)


class ServiceMetrics(BaseModel):
    service: str
    timestamp: str = Field(default_factory=utc_now_iso)
    request_count: int
    error_count: int
    error_rate: float
    throughput_rps: float
    throughput_rate_of_change: float
    latency_avg_ms: float
    latency_moving_avg_ms: float
    latency_p50_ms: float
    latency_p95_ms: float
    latency_p99_ms: float
    extra: Dict[str, Any] = Field(default_factory=dict)


class StructuredLogEntry(BaseModel):
    source_timestamp: str
    observation_timestamp: str = Field(default_factory=utc_now_iso)
    service: str
    level: str
    message: str
    event_id: Optional[str] = None
    shipment_id: Optional[str] = None
    request_id: Optional[str] = None
    trace_id: Optional[str] = None
    span_id: Optional[str] = None
    extra: Dict[str, Any] = Field(default_factory=dict)


class TraceSpanRecord(BaseModel):
    trace_id: str
    span_id: str
    parent_span_id: Optional[str] = None
    service: str
    operation: str
    start_timestamp: str
    end_timestamp: str
    duration_ms: float
    status: str = "OK"
    attributes: Dict[str, Any] = Field(default_factory=dict)
