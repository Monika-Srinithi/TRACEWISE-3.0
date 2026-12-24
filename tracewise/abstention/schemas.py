"""Typed Pydantic schemas for conformal calibration, abstention decisions, and API."""

from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

from tracewise.diagnosis.schemas import HypothesisPosterior
from tracewise.twin.schemas import FeatureVector, TelemetrySample


class DecisionStatus(str, Enum):
    ACCEPTED_KNOWN_DIAGNOSIS = "ACCEPTED_KNOWN_DIAGNOSIS"
    NORMAL_OPERATION = "NORMAL_OPERATION"
    AMBIGUOUS_DIAGNOSIS = "AMBIGUOUS_DIAGNOSIS"
    UNKNOWN_OR_OUT_OF_MODEL = "UNKNOWN_OR_OUT_OF_MODEL"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"


class ConformalHypothesisScore(BaseModel):
    hypothesis_id: str
    nonconformity_score: float
    conformal_p_value: float
    calibration_n: int
    in_prediction_set: bool


class CalibrationManifest(BaseModel):
    calibration_version: str
    created_at: str
    model_version: str
    model_sha256: str
    feature_version: str
    nonconformity_method: str
    dataset_path: str
    total_calibration_runs: int
    runs_per_hypothesis: Dict[str, int]
    seed_range: List[int]
    experiment_ids: List[str]
    exchangeability_note: str


class CalibrationArtifact(BaseModel):
    manifest: CalibrationManifest
    scores_by_hypothesis: Dict[str, List[float]]


class VerifiedDiagnosisRequest(BaseModel):
    samples: Optional[List[TelemetrySample]] = None
    feature_vector: Optional[FeatureVector] = None
    prior_scheme: Literal["uniform", "operational", "custom"] = "uniform"
    custom_priors: Optional[Dict[str, float]] = None
    significance_level: Optional[float] = Field(default=None, gt=0.0, lt=1.0)


class VerifiedDiagnosisResponse(BaseModel):
    decision_status: DecisionStatus
    accepted_hypothesis: Optional[str] = None
    leading_bayesian_hypothesis: Optional[str] = None
    leading_bayesian_posterior: float = 0.0
    significance_level: float
    prediction_set: List[str] = Field(default_factory=list)
    prediction_set_size: int = 0
    prediction_set_type: Literal["EMPTY", "SINGLETON", "MULTIPLE"] = "EMPTY"
    observation_coverage: float = 0.0
    evidence_quality: Literal["ADEQUATE", "DEGRADED", "INSUFFICIENT"] = "ADEQUATE"
    explanation: str
    model_version: str
    calibration_version: str
    nonconformity_method: str
    conformal_scores: List[ConformalHypothesisScore] = Field(default_factory=list)
    bayesian_posteriors: List[HypothesisPosterior] = Field(default_factory=list)
