"""Central Phase 7 Evidence Verification Gate."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from tracewise.abstention.schemas import DecisionStatus, VerifiedDiagnosisResponse
from tracewise.evidence_verification.schemas import (
    EvidenceGateDecision,
    EvidenceIdValidationResult,
    EvidenceIntegrityResult,
    EvidenceNecessityResult,
    EvidenceProvenanceResult,
)


@dataclass(frozen=True)
class GateEvaluation:
    decision: EvidenceGateDecision
    accepted_hypothesis: Optional[str]
    rationale: str


def evaluate_evidence_gate(
    *,
    id_validation: EvidenceIdValidationResult,
    provenance_validation: EvidenceProvenanceResult,
    integrity_validation: EvidenceIntegrityResult,
    necessity_analysis: EvidenceNecessityResult,
    diagnosis_response: VerifiedDiagnosisResponse,
    min_verified_records: int = 1,
) -> GateEvaluation:
    """Apply ordered deterministic gate checks. Valid hashes alone never accept a diagnosis."""
    if not id_validation.all_valid:
        return GateEvaluation(
            decision=EvidenceGateDecision.EVIDENCE_ID_FAILURE,
            accepted_hypothesis=None,
            rationale=f"Evidence ID validation failed for {len(id_validation.invalid_items)} record(s).",
        )

    if not provenance_validation.all_verified:
        return GateEvaluation(
            decision=EvidenceGateDecision.EVIDENCE_PROVENANCE_FAILURE,
            accepted_hypothesis=None,
            rationale="One or more evidence records failed provenance verification.",
        )

    if not integrity_validation.valid:
        return GateEvaluation(
            decision=EvidenceGateDecision.EVIDENCE_INTEGRITY_FAILURE,
            accepted_hypothesis=None,
            rationale=f"Cryptographic integrity check failed ({len(integrity_validation.findings)} finding(s)).",
        )

    status = diagnosis_response.decision_status
    if status == DecisionStatus.UNKNOWN_OR_OUT_OF_MODEL:
        return GateEvaluation(
            decision=EvidenceGateDecision.UNKNOWN_OR_OUT_OF_MODEL,
            accepted_hypothesis=None,
            rationale="Evidence verified, but diagnosis indicates out-of-model/unknown behaviour.",
        )

    if status == DecisionStatus.INSUFFICIENT_EVIDENCE or integrity_validation.verified_count < min_verified_records:
        return GateEvaluation(
            decision=EvidenceGateDecision.VERIFIED_BUT_INSUFFICIENT_EVIDENCE,
            accepted_hypothesis=None,
            rationale="Evidence integrity verified, but telemetry coverage/count is insufficient for diagnosis.",
        )

    if status == DecisionStatus.AMBIGUOUS_DIAGNOSIS:
        return GateEvaluation(
            decision=EvidenceGateDecision.INCONCLUSIVE_VERIFICATION,
            accepted_hypothesis=None,
            rationale="Evidence verified, but diagnosis remains ambiguous across multiple competing hypotheses.",
        )

    # Diagnosis is ACCEPTED_KNOWN_DIAGNOSIS or NORMAL_OPERATION
    has_support = (necessity_analysis.necessary_count + necessity_analysis.contributing_count) >= 1
    if not has_support:
        return GateEvaluation(
            decision=EvidenceGateDecision.DIAGNOSIS_NOT_SUPPORTED,
            accepted_hypothesis=None,
            rationale=(
                "Evidence hashes and provenance are valid, but necessity analysis found zero "
                "necessary or contributing evidence supporting the diagnosis."
            ),
        )

    return GateEvaluation(
        decision=EvidenceGateDecision.VERIFIED_DIAGNOSIS,
        accepted_hypothesis=diagnosis_response.accepted_hypothesis,
        rationale=(
            f"Verified diagnosis {diagnosis_response.accepted_hypothesis}: "
            f"{integrity_validation.verified_count} record(s) passed ID/provenance/integrity checks "
            f"with {necessity_analysis.necessary_count} necessary and {necessity_analysis.contributing_count} contributing."
        ),
    )
