"""Typed Pydantic schemas for telemetry samples, datasets, fingerprints, and inference."""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


class TelemetrySample(BaseModel):
    """Single timestamped telemetry observation collected from the live platform."""

    observation_timestamp: str
    producer_throughput_rps: Optional[float] = None
    producer_generated_count: Optional[float] = None
    broker_pending_count: Optional[float] = None
    broker_dead_letter_count: Optional[float] = None
    broker_queue_backlog: Optional[float] = None
    consumer_throughput_rps: Optional[float] = None
    consumer_latency_p50_ms: Optional[float] = None
    consumer_latency_p95_ms: Optional[float] = None
    consumer_latency_p99_ms: Optional[float] = None
    consumer_error_rate: Optional[float] = None
    validator_error_rate: Optional[float] = None
    validator_invalid_count: Optional[float] = None
    processor_throughput_rps: Optional[float] = None
    processor_latency_p50_ms: Optional[float] = None
    processor_latency_p95_ms: Optional[float] = None
    processor_latency_p99_ms: Optional[float] = None
    processor_db_latency_avg_ms: Optional[float] = None
    unhealthy_service_count: Optional[float] = None


class ExperimentTelemetryRecord(BaseModel):
    """Collected telemetry sequence for a single controlled experiment or baseline window."""

    experiment_id: str
    split: Literal["train", "calibration", "evaluation"]
    hypothesis_id: str
    mode: Literal["NORMAL", "SINGLE", "PAIR"]
    seed: int
    faults: List[Dict[str, Any]] = Field(default_factory=list)
    collection_started_at: str
    collection_ended_at: str
    feature_version: str
    platform_config: Dict[str, Any] = Field(default_factory=dict)
    samples: List[TelemetrySample]


class FeatureVector(BaseModel):
    """Extracted feature vector preserving missingness and temporal provenance."""

    feature_version: str
    window_start: Optional[str] = None
    window_end: Optional[str] = None
    sample_count: int
    values: Dict[str, Optional[float]]
    categorical_labels: Dict[str, str] = Field(default_factory=dict)
    missing_features: List[str] = Field(default_factory=list)
    coverage: float


class HypothesisFingerprint(BaseModel):
    """Learned statistical fingerprint for one hypothesis (NORMAL, SINGLE, or PAIR)."""

    hypothesis_id: str
    mode: Literal["NORMAL", "SINGLE", "PAIR"]
    sample_count: int
    feature_names: List[str]
    mean: Dict[str, float]
    std: Dict[str, float]
    median: Dict[str, float]
    mad: Dict[str, float]
    q25: Dict[str, float]
    q75: Dict[str, float]
    cov_matrix: List[List[float]]
    cov_inv: List[List[float]]
    categorical_probs: Dict[str, Dict[str, float]] = Field(default_factory=dict)
    uncertainty: float
    training_provenance: Dict[str, Any] = Field(default_factory=dict)


class HypothesisFitScore(BaseModel):
    """Fit assessment of an observation against a single hypothesis fingerprint."""

    hypothesis_id: str
    mode: Literal["NORMAL", "SINGLE", "PAIR"]
    log_likelihood: float
    mahalanobis_distance: float
    normalized_fit_score: float
    observed_feature_count: int
    strongest_matching_features: List[str] = Field(default_factory=list)


class FingerprintInferenceResult(BaseModel):
    """Output of the Phase 3 Twin Fingerprint inference interface (no diagnosis decision)."""

    model_version: str
    feature_version: str
    observation_coverage: float
    feature_vector: FeatureVector
    normal_fit: HypothesisFitScore
    hypothesis_fits: Dict[str, HypothesisFitScore]
