"""Typed Pydantic schemas for investigation queries, evidence, planning, and results."""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional
from uuid import uuid4

from pydantic import BaseModel, Field

from logistics_platform.common.schemas import utc_now_iso
from tracewise.abstention.schemas import DecisionStatus, VerifiedDiagnosisResponse
from tracewise.twin.schemas import FeatureVector


class QueryDefinition(BaseModel):
    query_id: str
    target_service: str
    metric_name: str
    target_feature_name: str
    endpoint: str
    method: Literal["GET", "SQL_RO"] = "GET"
    expected_cost: float = Field(gt=0.0)
    expected_latency_ms: float = Field(gt=0.0)
    required_permission: Literal["READ_ONLY"] = "READ_ONLY"
    freshness_sec: float = 5.0
    overlap_group: str
    supported_hypotheses: List[str] = Field(default_factory=list)
    description: str


class EvidenceObservation(BaseModel):
    evidence_id: str = Field(default_factory=lambda: f"EVD_{uuid4().hex[:8].upper()}")
    query_id: str
    source_id: str
    observation_timestamp: str = Field(default_factory=utc_now_iso)
    window_start: Optional[str] = None
    window_end: Optional[str] = None
    metric_name: str
    target_feature_name: str
    value: Optional[float] = None
    data_version: str = "1.0"
    overlap_group: str
    is_duplicate: bool = False
    is_overlapping: bool = False
    statistically_integrated: bool = False
    validation_notes: List[str] = Field(default_factory=list)


class QueryRankItem(BaseModel):
    query_id: str
    target_service: str
    target_feature_name: str
    expected_information_gain: float
    expected_cost: float
    expected_latency_ms: float
    effective_cost: float
    utility: float
    feasible: bool
    skip_reason: Optional[str] = None
    rationale: str


class InvestigationStepRecord(BaseModel):
    step_index: int
    selected_query_id: str
    predicted_eig: float
    actual_entropy_reduction: float
    query_latency_ms: float
    query_cost: float
    observation: EvidenceObservation
    updated_decision_status: DecisionStatus
    updated_leading_hypothesis: Optional[str] = None
    updated_leading_posterior: float
    updated_prediction_set_size: int


class InvestigationPlanRequest(BaseModel):
    feature_vector: FeatureVector
    executed_query_ids: List[str] = Field(default_factory=list)
    remaining_budget: Optional[float] = None
    selection_policy: Literal["cost_aware_ig", "ig_only", "fixed_priority", "random"] = "cost_aware_ig"
    significance_level: Optional[float] = None


class InvestigationRunRequest(BaseModel):
    initial_feature_vector: FeatureVector
    selection_policy: Literal["cost_aware_ig", "ig_only", "fixed_priority", "random"] = "cost_aware_ig"
    max_steps: Optional[int] = Field(default=None, ge=0, le=10)
    total_cost_budget: Optional[float] = Field(default=None, gt=0.0, le=50.0)
    significance_level: Optional[float] = None
    seed: int = 42


class InvestigationResult(BaseModel):
    planner_version: str
    selection_policy: str
    initial_status: DecisionStatus
    final_status: DecisionStatus
    accepted_hypothesis: Optional[str] = None
    initial_entropy: float
    final_entropy: float
    queries_executed: int
    total_cost: float
    total_latency_ms: float
    duplicate_count: int
    overlap_count: int
    conformal_guarantee_preserved: bool = True
    stop_reason: str
    steps: List[InvestigationStepRecord] = Field(default_factory=list)
    final_verified_response: VerifiedDiagnosisResponse
