"""Typed schemas for Bayesian diagnosis inputs, posteriors, and evidence explanations."""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

from tracewise.twin.schemas import FeatureVector, TelemetrySample


class HypothesisPosterior(BaseModel):
    hypothesis_id: str
    mode: Literal["NORMAL", "SINGLE", "PAIR"]
    prior_probability: float
    log_likelihood: float
    posterior_probability: float
    rank: int
    mahalanobis_distance: float
    normalized_fit_score: float


class FeatureEvidenceItem(BaseModel):
    feature: str
    observed_value: float
    hypothesis_mean: float
    z_score: float


class EvidenceExplanation(BaseModel):
    hypothesis_id: str
    rank: int
    posterior_probability: float
    supporting_features: List[FeatureEvidenceItem] = Field(default_factory=list)
    contradicting_features: List[FeatureEvidenceItem] = Field(default_factory=list)
    missing_features: List[str] = Field(default_factory=list)
    distinguishing_features: List[str] = Field(default_factory=list)
    competing_hypotheses: List[str] = Field(default_factory=list)


class DiagnosisRequest(BaseModel):
    samples: Optional[List[TelemetrySample]] = None
    feature_vector: Optional[FeatureVector] = None
    prior_scheme: Literal["uniform", "operational", "custom"] = "uniform"
    custom_priors: Optional[Dict[str, float]] = None
    window_size: Optional[int] = Field(default=None, ge=1, le=50)


class DiagnosisResponse(BaseModel):
    status: Literal["OK", "INSUFFICIENT_EVIDENCE"]
    message: str
    leading_hypothesis: Optional[str] = None
    leading_posterior: float = 0.0
    posterior_entropy: float = 0.0
    top1_top2_margin: float = 0.0
    observation_coverage: float = 0.0
    window_count: int = 0
    model_version: str
    engine_version: str
    prior_scheme: str
    posteriors: List[HypothesisPosterior] = Field(default_factory=list)
    explanations: List[EvidenceExplanation] = Field(default_factory=list)
    closed_world_note: str = (
        "Closed-world Bayesian posterior over 16 known hypotheses; unknown/out-of-model fault "
        "abstention is handled in Phase 5."
    )
