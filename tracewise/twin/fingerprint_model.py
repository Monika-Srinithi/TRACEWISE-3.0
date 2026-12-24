"""Learned Twin Fingerprint model representation and JSON serialization."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Tuple

from pydantic import BaseModel, Field

from tracewise.twin.schemas import HypothesisFingerprint

MODEL_FEATURES: Tuple[str, ...] = (
    "producer_gen_rate",
    "validator_invalid_rate",
    "broker_dead_letter_rate",
    "broker_pending_count__mean",
    "broker_pending_count__slope",
    "consumer_latency_p99_ms__max",
    "validator_error_rate__mean",
    "processor_latency_p99_ms__max",
    "processor_to_consumer_latency_ratio",
    "unhealthy_service_count__mean",
)


class TwinFingerprintModel(BaseModel):
    """Serializable learned statistical twin across NORMAL + 15 fault hypotheses."""

    model_version: str
    feature_version: str
    trained_at: str
    feature_names: List[str] = Field(default_factory=lambda: list(MODEL_FEATURES))
    normal_medians: Dict[str, float]
    normal_scales: Dict[str, float]
    fingerprints: Dict[str, HypothesisFingerprint]
    pair_non_additivity: Dict[str, float] = Field(default_factory=dict)
    training_metadata: Dict[str, Any] = Field(default_factory=dict)

    def save(self, path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.model_dump_json(indent=2), encoding="utf-8")
        return path

    @classmethod
    def load(cls, path: Path) -> "TwinFingerprintModel":
        return cls.model_validate_json(path.read_text(encoding="utf-8"))
