"""Typed Pydantic schemas for Phase 8 counterfactual rehearsal and safety decisions."""

from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Literal, Optional
from uuid import uuid4

from pydantic import BaseModel, Field

from logistics_platform.common.schemas import utc_now_iso
from tracewise.abstention.schemas import DecisionStatus
from tracewise.evidence_verification.schemas import (
    EvidenceGateDecision,
    EvidenceManifest,
    EvidenceRecord,
)


class SafetyVerdict(str, Enum):
    SAFE_IN_SIMULATION = "SAFE_IN_SIMULATION"
    UNSAFE_IN_SIMULATION = "UNSAFE_IN_SIMULATION"
    INCONCLUSIVE_SAFETY = "INCONCLUSIVE_SAFETY"
    UNSUPPORTED_INTERVENTION = "UNSUPPORTED_INTERVENTION"


class InterventionDecision(str, Enum):
    REHEARSAL_APPROVED = "REHEARSAL_APPROVED"
    REHEARSAL_REJECTED = "REHEARSAL_REJECTED"
    REHEARSAL_INCONCLUSIVE = "REHEARSAL_INCONCLUSIVE"
    UNSUPPORTED_DIAGNOSIS = "UNSUPPORTED_DIAGNOSIS"
    UNSAFE_INTERVENTION = "UNSAFE_INTERVENTION"
    INVALID_INTERVENTION = "INVALID_INTERVENTION"


class InterventionDefinition(BaseModel):
    intervention_id: str
    target_component: str
    supported_hypotheses: List[str]
    description: str
    default_parameters: Dict[str, float] = Field(default_factory=dict)
    parameter_bounds: Dict[str, List[float]] = Field(default_factory=dict)
    expected_effects: Dict[str, str] = Field(default_factory=dict)
    possible_side_effects: List[str] = Field(default_factory=list)
    resource_cost: float = Field(gt=0.0)
    simulation_supported: bool = True


class SimulationState(BaseModel):
    scenario_hypothesis: str
    active_faults: List[str] = Field(default_factory=list)
    applied_intervention_id: Optional[str] = None
    intervention_parameters: Dict[str, float] = Field(default_factory=dict)
    is_baseline: bool = True


class SimulationObservation(BaseModel):
    repetition_index: int
    seed: int
    metrics: Dict[str, float]


class SimulationOutcome(BaseModel):
    outcome_id: str = Field(default_factory=lambda: f"SIMOUT_{uuid4().hex[:8].upper()}")
    is_baseline: bool
    n_repetitions: int
    seeds: List[int]
    mean_metrics: Dict[str, float]
    std_metrics: Dict[str, float]
    observations: List[SimulationObservation] = Field(default_factory=list)


class MetricComparison(BaseModel):
    metric: str
    direction: Literal["lower_is_better", "higher_is_better"]
    baseline_mean: float
    intervention_mean: float
    absolute_change: float
    relative_change_pct: float
    paired_std: float
    ci95_low: float
    ci95_high: float
    cohens_d: float
    improved: bool
    regressed: bool


class SafetyAssessment(BaseModel):
    verdict: SafetyVerdict
    hard_violations: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    rationale: str


class CounterfactualResult(BaseModel):
    experiment_id: str = Field(default_factory=lambda: f"CFEXP_{uuid4().hex[:8].upper()}")
    simulation_version: str
    seed: int
    scenario_hypothesis: str
    intervention_id: str
    baseline_outcome: SimulationOutcome
    intervention_outcome: SimulationOutcome
    metric_comparisons: List[MetricComparison]
    safety_assessment: SafetyAssessment


class RehearsalRequest(BaseModel):
    investigation_id: str
    diagnosed_hypothesis: Optional[str] = None
    diagnosis_status: DecisionStatus
    evidence_gate_decision: EvidenceGateDecision
    evidence_records: List[EvidenceRecord] = Field(default_factory=list)
    manifest: Optional[EvidenceManifest] = None
    intervention_id: Optional[str] = None
    intervention_parameters: Dict[str, float] = Field(default_factory=dict)
    seed: int = 80_000
    n_repetitions: Optional[int] = Field(default=None, ge=2, le=50)


class RehearsalReport(BaseModel):
    experiment_id: str
    investigation_id: str
    diagnosis_reference: Optional[str] = None
    evidence_manifest_hash: Optional[str] = None
    verified_evidence_ids: List[str] = Field(default_factory=list)
    manifest_verified: bool
    simulation_version: str
    seed: int
    timestamp: str = Field(default_factory=utc_now_iso)
    intervention_id: Optional[str] = None
    decision: InterventionDecision
    decision_rationale: str
    counterfactual_result: Optional[CounterfactualResult] = None
    simulation_disclaimer: str = (
        "REHEARSAL_APPROVED reflects simulated twin criteria only and does NOT authorize "
        "automatic live production remediation."
    )
