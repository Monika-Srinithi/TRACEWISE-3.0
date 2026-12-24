"""Minimal, non-invasive runtime fault-control hooks for Phase 1 services.

Services store only raw operational parameters (delays, multipliers, corruption rate)
and never receive or store experiment IDs, fault types, or ground-truth labels.
"""

from __future__ import annotations

import os
import random
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Dict, Optional

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

DEFAULT_CONTROLLER_TOKEN = "tw-local-fault-ctrl-token"


class RuntimeFaultParams(BaseModel):
    delay_ms: float = Field(default=0.0, ge=0.0, le=5000.0)
    interval_multiplier: float = Field(default=1.0, ge=1.0, le=20.0)
    visibility_delay_sec: float = Field(default=0.0, ge=0.0, le=10.0)
    corruption_rate: float = Field(default=0.0, ge=0.0, le=1.0)
    seed: Optional[int] = None


@dataclass
class FaultHookState:
    """Thread-safe runtime fault parameter holder for a single microservice."""

    service_name: str
    _lock: threading.Lock = field(default_factory=threading.Lock)
    active: bool = False
    delay_ms: float = 0.0
    interval_multiplier: float = 1.0
    visibility_delay_sec: float = 0.0
    corruption_rate: float = 0.0
    seed: int = 42
    _rng: random.Random = field(default_factory=lambda: random.Random(42))

    def apply(self, params: RuntimeFaultParams) -> Dict[str, Any]:
        with self._lock:
            self.active = True
            self.delay_ms = params.delay_ms
            self.interval_multiplier = params.interval_multiplier
            self.visibility_delay_sec = params.visibility_delay_sec
            self.corruption_rate = params.corruption_rate
            self.seed = params.seed if params.seed is not None else 42
            self._rng = random.Random(self.seed)
            return self.snapshot()

    def clear(self) -> Dict[str, Any]:
        with self._lock:
            self.active = False
            self.delay_ms = 0.0
            self.interval_multiplier = 1.0
            self.visibility_delay_sec = 0.0
            self.corruption_rate = 0.0
            return self.snapshot()

    def snapshot(self) -> Dict[str, Any]:
        return {
            "service": self.service_name,
            "active": self.active,
            "delay_ms": self.delay_ms,
            "interval_multiplier": self.interval_multiplier,
            "visibility_delay_sec": self.visibility_delay_sec,
            "corruption_rate": self.corruption_rate,
        }

    def maybe_corrupt_event(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            if not self.active or self.corruption_rate <= 0.0:
                return payload
            if self._rng.random() >= self.corruption_rate:
                return payload
            corrupted = dict(payload)
            corrupted["status"] = "CORRUPTED_SCHEMA_STATE"
            corrupted["weight_kg"] = -5.0
            return corrupted

    def sleep_delay_sync(self) -> None:
        with self._lock:
            d = self.delay_ms if self.active else 0.0
        if d > 0:
            time.sleep(d / 1000.0)


def _verify_token(token: Optional[str]) -> None:
    expected = os.getenv("TW_FAULT_CONTROLLER_TOKEN", DEFAULT_CONTROLLER_TOKEN)
    if token != expected:
        raise HTTPException(status_code=403, detail="Invalid fault controller token")


def create_fault_control_router(state: FaultHookState) -> APIRouter:
    """Create local-only control endpoints for applying/clearing runtime fault parameters."""
    router = APIRouter(prefix="/_control", tags=["fault-control"])

    @router.post("/fault")
    def apply_fault(
        params: RuntimeFaultParams,
        x_fault_controller_token: Optional[str] = Header(default=None),
    ) -> Dict[str, Any]:
        _verify_token(x_fault_controller_token)
        return state.apply(params)

    @router.delete("/fault")
    def clear_fault(
        x_fault_controller_token: Optional[str] = Header(default=None),
    ) -> Dict[str, Any]:
        _verify_token(x_fault_controller_token)
        return state.clear()

    @router.get("/fault")
    def get_fault_state(
        x_fault_controller_token: Optional[str] = Header(default=None),
    ) -> Dict[str, Any]:
        _verify_token(x_fault_controller_token)
        return state.snapshot()

    return router
