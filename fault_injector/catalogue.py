"""Fault catalogue definitions, parameter bounds, and validation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Literal, Optional
from uuid import uuid4

from pydantic import BaseModel, Field, model_validator


class FaultSpec(BaseModel):
    """Validated specification of a single fault to inject."""

    fault_id: str = Field(default_factory=lambda: f"FLT_{uuid4().hex[:8].upper()}")
    fault_type: str
    parameters: Dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_against_catalogue(self) -> "FaultSpec":
        defn = FAULT_CATALOGUE.get(self.fault_type)
        if defn is None:
            raise ValueError(f"Unsupported fault_type: {self.fault_type!r}. Valid: {sorted(FAULT_CATALOGUE)}")
        merged = dict(defn.default_params)
        merged.update(self.parameters)

        for key in merged:
            if key not in defn.param_bounds:
                raise ValueError(f"Unknown parameter {key!r} for fault {self.fault_type!r}")

        for key, (low, high) in defn.param_bounds.items():
            val = merged[key]
            if not isinstance(val, (int, float)) or isinstance(val, bool):
                raise ValueError(f"Parameter {key!r} must be numeric, got {type(val).__name__}")
            if not (low <= float(val) <= high):
                raise ValueError(f"Parameter {key!r}={val} out of bounds [{low}, {high}]")
            merged[key] = float(val)

        self.parameters = merged
        return self


class CreateExperimentRequest(BaseModel):
    """Request to create a single-fault or pair-fault experiment."""

    experiment_id: Optional[str] = None
    faults: List[FaultSpec] = Field(..., min_length=1, max_length=2)
    seed: int = Field(default=42, ge=0, le=2**31 - 1)
    notes: Optional[str] = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def validate_fault_combination(self) -> "CreateExperimentRequest":
        if len(self.faults) == 2:
            if self.faults[0].fault_type == self.faults[1].fault_type:
                raise ValueError("Pair-fault experiment must combine two distinct fault types")
        return self

    @property
    def mode(self) -> Literal["SINGLE", "PAIR"]:
        return "PAIR" if len(self.faults) == 2 else "SINGLE"


@dataclass(frozen=True)
class FaultDefinition:
    fault_type: str
    target_service: str
    description: str
    default_params: Dict[str, float]
    param_bounds: Dict[str, tuple[float, float]]
    expected_impact: Dict[str, str]
    recovery_mechanism: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "fault_type": self.fault_type,
            "target_service": self.target_service,
            "description": self.description,
            "default_params": self.default_params,
            "param_bounds": {k: list(v) for k, v in self.param_bounds.items()},
            "expected_impact": self.expected_impact,
            "recovery_mechanism": self.recovery_mechanism,
        }


FAULT_CATALOGUE: Dict[str, FaultDefinition] = {
    "producer_slowdown": FaultDefinition(
        fault_type="producer_slowdown",
        target_service="producer",
        description="Slows continuous event generation by multiplying producer interval and adding bounded delay.",
        default_params={"interval_multiplier": 6.0, "delay_ms": 0.0},
        param_bounds={"interval_multiplier": (1.5, 20.0), "delay_ms": (0.0, 2000.0)},
        expected_impact={
            "producer.throughput_rps": "DOWN",
            "consumer.throughput_rps": "DOWN",
            "processor.throughput_rps": "DOWN",
        },
        recovery_mechanism="Reset producer interval_multiplier=1.0 and delay_ms=0.0 via DELETE /_control/fault.",
    ),
    "broker_backlog": FaultDefinition(
        fault_type="broker_backlog",
        target_service="broker",
        description="Delays message visibility in the broker stream, causing queue backlog to accumulate.",
        default_params={"visibility_delay_sec": 3.0},
        param_bounds={"visibility_delay_sec": (0.5, 10.0)},
        expected_impact={
            "broker.queue_backlog": "UP",
            "consumer.throughput_rps": "DOWN",
        },
        recovery_mechanism="Reset broker visibility_delay_sec=0.0 so queued messages drain immediately.",
    ),
    "consumer_slowdown": FaultDefinition(
        fault_type="consumer_slowdown",
        target_service="consumer",
        description="Adds bounded per-message processing delay in the consumer service.",
        default_params={"delay_ms": 350.0},
        param_bounds={"delay_ms": (50.0, 3000.0)},
        expected_impact={
            "consumer.latency_avg_ms": "UP",
            "consumer.throughput_rps": "DOWN",
            "broker.queue_backlog": "UP",
        },
        recovery_mechanism="Reset consumer delay_ms=0.0 via DELETE /_control/fault.",
    ),
    "schema_corruption": FaultDefinition(
        fault_type="schema_corruption",
        target_service="producer",
        description="Deterministically corrupts generated shipment events (status/weight) using the experiment seed.",
        default_params={"corruption_rate": 0.8},
        param_bounds={"corruption_rate": (0.1, 1.0)},
        expected_impact={
            "schema_validator.error_rate": "UP",
            "broker.dead_letter_count": "UP",
            "processor.throughput_rps": "DOWN",
        },
        recovery_mechanism="Reset producer corruption_rate=0.0 via DELETE /_control/fault.",
    ),
    "processor_slowdown": FaultDefinition(
        fault_type="processor_slowdown",
        target_service="processor",
        description="Adds bounded processing delay before DB commit in the operational processor.",
        default_params={"delay_ms": 350.0},
        param_bounds={"delay_ms": (50.0, 3000.0)},
        expected_impact={
            "processor.latency_avg_ms": "UP",
            "processor.latency_p95_ms": "UP",
            "consumer.latency_avg_ms": "UP",
        },
        recovery_mechanism="Reset processor delay_ms=0.0 via DELETE /_control/fault.",
    ),
}
