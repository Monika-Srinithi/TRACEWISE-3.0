"""Typed Pydantic schemas for Phase 9 Remediation Recommendation & Human Approval Packages."""

from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, field_validator


class ApprovalStatus(str, Enum):
    PENDING_HUMAN_APPROVAL = "PENDING_HUMAN_APPROVAL"
    APPROVED_NOT_EXECUTED = "APPROVED_NOT_EXECUTED"
    REJECTED = "REJECTED"
    MODIFICATIONS_REQUESTED = "MODIFICATIONS_REQUESTED"
    BLOCKED_INELIGIBLE = "BLOCKED_INELIGIBLE"
    INCOMPLETE_PACKAGE = "INCOMPLETE_PACKAGE"


class HumanDecisionAction(str, Enum):
    APPROVE = "APPROVE"
    REJECT = "REJECT"
    REQUEST_MODIFICATIONS = "REQUEST_MODIFICATIONS"


class RecommendedIntervention(BaseModel):
    intervention_id: str
    target_component: str
    affected_operational_services: List[str] = Field(default_factory=list)
    description: str
    parameters: Dict[str, float] = Field(default_factory=dict)
    expected_effects: Dict[str, str] = Field(default_factory=dict)
    resource_cost: float
    catalogue_discrepancy_note: Optional[str] = None


class ProvenanceIntegritySummary(BaseModel):
    evidence_gate_decision: str
    manifest_verified: bool
    evidence_manifest_hash: Optional[str] = None
    id_all_valid: Optional[bool] = None
    provenance_all_verified: Optional[bool] = None
    integrity_valid: Optional[bool] = None
    conformal_guarantee_preserved: Optional[bool] = None


class SimulationImpactEstimate(BaseModel):
    simulation_version: str
    rehearsal_experiment_id: Optional[str] = None
    rehearsal_decision: str
    safety_verdict: Optional[str] = None
    n_repetitions: Optional[int] = None
    seed: Optional[int] = None
    hard_violations: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    key_metric_changes: List[Dict[str, Any]] = Field(default_factory=list)
    simulation_disclaimer: str = (
        "ESTIMATED FROM ISOLATED TWIN SIMULATION (cf-sim-v1.0 CRN) — "
        "NOT a live production measurement and does NOT authorize execution."
    )


class MeasuredTelemetryEvidence(BaseModel):
    source_label: Literal["MEASURED_LIVE_TELEMETRY", "EVALUATION_FIXTURE"] = "MEASURED_LIVE_TELEMETRY"
    sample_count: int = 0
    latest_sample: Dict[str, Any] = Field(default_factory=dict)
    observed_anomalies: List[str] = Field(default_factory=list)
    read_only_observations: List[Dict[str, Any]] = Field(default_factory=list)


class LlmNarrativeSection(BaseModel):
    generated_by_model: Optional[str] = None
    authoritative: Literal[False] = False
    incident_narrative: Optional[str] = None
    justification_narrative: Optional[str] = None
    note: str = (
        "Non-authoritative explanatory text. Deterministic gates and human approval govern all decisions."
    )


class HumanApproverRecord(BaseModel):
    approver_id: str
    approver_role: Optional[str] = None
    decision: HumanDecisionAction
    rationale: Optional[str] = None
    decided_at: str


class ApprovalAuditEntry(BaseModel):
    audit_id: str
    package_id: str
    event_type: str
    actor: str
    actor_role: Optional[str] = None
    previous_status: Optional[str] = None
    new_status: str
    rationale: Optional[str] = None
    execution_status: Literal["NOT_EXECUTED"] = "NOT_EXECUTED"
    timestamp: str


class EligibilityResult(BaseModel):
    eligible: bool
    status: Literal["ELIGIBLE", "BLOCKED_INELIGIBLE", "INCOMPLETE_PACKAGE"]
    reasons: List[str] = Field(default_factory=list)


class ApprovalPackage(BaseModel):
    # 1–2: Identifiers
    package_id: str
    experiment_id: str
    workflow_id: Optional[str] = None
    # 3–4: Incident & verified root cause
    incident_summary: str
    verified_root_cause: Optional[str] = None
    diagnosis_status: str
    bayesian_posterior: float = 0.0
    conformal_prediction_set: List[str] = Field(default_factory=list)
    # 5–6: Supporting evidence & provenance/integrity
    supporting_evidence_ids: List[str] = Field(default_factory=list)
    provenance_and_integrity: ProvenanceIntegritySummary
    # 7–9: Recommendation, justification, expected impact
    recommended_intervention: Optional[RecommendedIntervention] = None
    technical_justification: str
    expected_impact: SimulationImpactEstimate
    # 10–12: Risks, side effects/blast radius, preconditions
    risks: List[str] = Field(default_factory=list)
    side_effects: List[str] = Field(default_factory=list)
    blast_radius: List[str] = Field(default_factory=list)
    preconditions: List[str] = Field(default_factory=list)
    # 13–17: Validation, acceptance, monitoring, rollback
    validation_procedure: List[str] = Field(default_factory=list)
    acceptance_criteria: List[str] = Field(default_factory=list)
    monitoring_requirements: List[str] = Field(default_factory=list)
    rollback_triggers: List[str] = Field(default_factory=list)
    rollback_procedure: List[str] = Field(default_factory=list)
    # Explicitly separated evidence provenance layers
    measured_telemetry: MeasuredTelemetryEvidence
    llm_narrative: LlmNarrativeSection = Field(default_factory=LlmNarrativeSection)
    # 18–21: Human approver, timestamp, approval status, permanent NOT_EXECUTED
    human_approver: Optional[HumanApproverRecord] = None
    created_at: str
    updated_at: str
    approval_status: ApprovalStatus
    execution_status: Literal["NOT_EXECUTED"] = "NOT_EXECUTED"
    eligibility_reasons: List[str] = Field(default_factory=list)
    # Round 2 — Assurance Arena extensions (optional, backward compatible)
    tournament_summary: Optional[Dict[str, Any]] = None
    rollback_readiness: Optional[Dict[str, Any]] = None
    passport_hash: Optional[str] = None
    bound_passport_hash: Optional[str] = None
    approval_invalidated: bool = False
    non_execution_notice: str = (
        "HUMAN APPROVAL GATE: Even after approval, NO operational changes are applied. "
        "Execution status permanently remains NOT_EXECUTED."
    )

    @field_validator("execution_status")
    @classmethod
    def enforce_not_executed(cls, value: str) -> str:
        if value != "NOT_EXECUTED":
            raise ValueError("Phase 9 strictly enforces execution_status='NOT_EXECUTED'.")
        return value


class GeneratePackageRequest(BaseModel):
    experiment_id: str
    workflow_id: Optional[str] = None
    data_source: Literal["MEASURED_LIVE_TELEMETRY", "EVALUATION_FIXTURE"] = "MEASURED_LIVE_TELEMETRY"
    diagnosis_status: str
    accepted_hypothesis: Optional[str] = None
    leading_hypothesis: Optional[str] = None
    bayesian_posterior: float = 0.0
    conformal_prediction_set: List[str] = Field(default_factory=list)
    evidence_gate_decision: str
    evidence_records: List[Dict[str, Any]] = Field(default_factory=list)
    evidence_report: Optional[Dict[str, Any]] = None
    rehearsal_report: Optional[Dict[str, Any]] = None
    measured_samples: List[Dict[str, Any]] = Field(default_factory=list)
    observed_anomalies: List[str] = Field(default_factory=list)
    read_only_observations: List[Dict[str, Any]] = Field(default_factory=list)
    conformal_guarantee_preserved: Optional[bool] = None
    llm_model_used: Optional[str] = None
    llm_incident_narrative: Optional[str] = None
    llm_justification_narrative: Optional[str] = None
    # Optional overrides for completeness testing (never invent missing playbooks)
    override_risks: Optional[List[str]] = None
    override_validation_procedure: Optional[List[str]] = None
    override_rollback_procedure: Optional[List[str]] = None


class HumanDecisionRequest(BaseModel):
    approver_id: str = Field(..., min_length=1, max_length=120)
    approver_role: Optional[str] = Field(default="Human Operator", max_length=120)
    decision: HumanDecisionAction
    rationale: Optional[str] = Field(default=None, max_length=2000)
    expected_passport_hash: Optional[str] = Field(default=None, max_length=128)


class ModifyPackageRequest(BaseModel):
    actor: str = Field(..., min_length=1, max_length=120)
    reason: str = Field(..., min_length=1, max_length=1000)
    risks: Optional[List[str]] = None
    validation_procedure: Optional[List[str]] = None
    acceptance_criteria: Optional[List[str]] = None
    monitoring_requirements: Optional[List[str]] = None
    rollback_triggers: Optional[List[str]] = None
    rollback_procedure: Optional[List[str]] = None


class TournamentRequest(BaseModel):
    scenario_hypothesis: Optional[str] = None
    diagnosis_status: str = "ACCEPTED_KNOWN_DIAGNOSIS"
    evidence_gate_decision: str = "VERIFIED_DIAGNOSIS"
    manifest_verified: bool = True
    seed: int = 8801
    n_repetitions: int = Field(default=10, ge=2, le=50)


class RollbackSimRequest(BaseModel):
    scenario_hypothesis: Optional[str] = None
    intervention_id: Optional[str] = None
    parameters: Dict[str, float] = Field(default_factory=dict)
    seed: int = 8801
    n_repetitions: int = Field(default=10, ge=1, le=50)
    residual_spike_ms: float = 0.0


class CatalogueMappingResponse(BaseModel):
    eligible_mappings: Dict[str, str]
    excluded_interventions: Dict[str, str]
    discrepancies: List[str]
    all_catalogue_entries: List[Dict[str, Any]]
