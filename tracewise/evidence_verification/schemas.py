"""Typed Pydantic schemas for Phase 7 evidence verification, commitments, and gate."""

from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

from logistics_platform.common.schemas import utc_now_iso
from tracewise.abstention.schemas import DecisionStatus, VerifiedDiagnosisResponse
from tracewise.twin.schemas import FeatureVector


class ProvenanceStatus(str, Enum):
    VERIFIED_PROVENANCE = "VERIFIED_PROVENANCE"
    INVALID_PROVENANCE = "INVALID_PROVENANCE"
    INCOMPLETE_PROVENANCE = "INCOMPLETE_PROVENANCE"
    UNVERIFIABLE_SOURCE = "UNVERIFIABLE_SOURCE"


class NecessityClass(str, Enum):
    NECESSARY = "NECESSARY"
    CONTRIBUTING = "CONTRIBUTING"
    REDUNDANT = "REDUNDANT"
    IRRELEVANT = "IRRELEVANT"
    CONTRADICTORY = "CONTRADICTORY"
    INCONCLUSIVE = "INCONCLUSIVE"


class EvidenceGateDecision(str, Enum):
    VERIFIED_DIAGNOSIS = "VERIFIED_DIAGNOSIS"
    VERIFIED_BUT_INSUFFICIENT_EVIDENCE = "VERIFIED_BUT_INSUFFICIENT_EVIDENCE"
    EVIDENCE_INTEGRITY_FAILURE = "EVIDENCE_INTEGRITY_FAILURE"
    EVIDENCE_PROVENANCE_FAILURE = "EVIDENCE_PROVENANCE_FAILURE"
    EVIDENCE_ID_FAILURE = "EVIDENCE_ID_FAILURE"
    DIAGNOSIS_NOT_SUPPORTED = "DIAGNOSIS_NOT_SUPPORTED"
    INCONCLUSIVE_VERIFICATION = "INCONCLUSIVE_VERIFICATION"
    UNKNOWN_OR_OUT_OF_MODEL = "UNKNOWN_OR_OUT_OF_MODEL"


class EvidenceRecord(BaseModel):
    evidence_id: str
    investigation_id: str
    query_id: str
    source_service: str
    source_id: str
    metric_name: str
    target_feature_name: str
    value: Optional[float] = None
    observation_timestamp: str
    window_start: Optional[str] = None
    window_end: Optional[str] = None
    data_version: str = "1.0"
    overlap_group: str
    statistically_integrated: bool = True
    is_duplicate: bool = False
    is_overlapping: bool = False


class EvidenceIdCheckItem(BaseModel):
    evidence_id: str
    valid: bool
    reason: Optional[str] = None


class EvidenceIdValidationResult(BaseModel):
    all_valid: bool
    valid_ids: List[str] = Field(default_factory=list)
    invalid_items: List[EvidenceIdCheckItem] = Field(default_factory=list)


class EvidenceProvenanceItem(BaseModel):
    evidence_id: str
    status: ProvenanceStatus
    reason: Optional[str] = None


class EvidenceProvenanceResult(BaseModel):
    all_verified: bool
    items: List[EvidenceProvenanceItem] = Field(default_factory=list)


class EvidenceCommitment(BaseModel):
    evidence_id: str
    investigation_id: str
    sequence_number: int
    canonical_version: str
    hash_algorithm: str = "sha256"
    evidence_hash: str
    previous_commitment_hash: str
    commitment_hash: str
    commitment_timestamp: str = Field(default_factory=utc_now_iso)


class EvidenceManifest(BaseModel):
    investigation_id: str
    commitment_version: str
    canonical_version: str
    hash_algorithm: str = "sha256"
    record_count: int
    commitments: List[EvidenceCommitment] = Field(default_factory=list)
    manifest_hash: str
    trust_anchor_note: str = (
        "Local SHA-256 hash chain anchored in isolated SQLite registry; "
        "tamper-evident against partial record edits but not against an adversary with full root write access."
    )
    created_at: str = Field(default_factory=utc_now_iso)


class IntegrityFinding(BaseModel):
    evidence_id: Optional[str] = None
    reason_code: str
    detail: str


class EvidenceIntegrityResult(BaseModel):
    valid: bool
    verified_count: int
    findings: List[IntegrityFinding] = Field(default_factory=list)


class EvidenceNecessityItem(BaseModel):
    evidence_id: str
    target_feature_name: str
    overlap_group: str
    classification: NecessityClass
    top_hypothesis_before: Optional[str] = None
    top_hypothesis_after: Optional[str] = None
    top_hypothesis_changed: bool = False
    decision_changed: bool = False
    top_prob_delta: float = 0.0
    total_variation_distance: float = 0.0
    kl_divergence: float = 0.0
    entropy_delta: float = 0.0
    rationale: str


class EvidenceNecessityResult(BaseModel):
    leading_hypothesis: Optional[str] = None
    items: List[EvidenceNecessityItem] = Field(default_factory=list)
    necessary_count: int = 0
    contributing_count: int = 0
    redundant_count: int = 0
    irrelevant_count: int = 0
    contradictory_count: int = 0
    inconclusive_count: int = 0


class EvidenceVerificationRequest(BaseModel):
    investigation_id: str
    evidence_records: List[EvidenceRecord]
    feature_vector: FeatureVector
    diagnosis_response: VerifiedDiagnosisResponse
    conformal_guarantee_preserved: bool = False
    manifest: Optional[EvidenceManifest] = None


class VerificationReport(BaseModel):
    investigation_id: str
    verifier_version: str
    gate_decision: EvidenceGateDecision
    decision_rationale: str
    accepted_hypothesis: Optional[str] = None
    diagnosis_status: DecisionStatus
    conformal_guarantee_preserved: bool
    id_validation: EvidenceIdValidationResult
    provenance_validation: EvidenceProvenanceResult
    integrity_validation: EvidenceIntegrityResult
    necessity_analysis: EvidenceNecessityResult
    manifest: EvidenceManifest
    verified_at: str = Field(default_factory=utc_now_iso)
