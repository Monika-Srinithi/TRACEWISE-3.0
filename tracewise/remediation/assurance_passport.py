"""Part 3 — Canonical Evidence-to-Action Assurance Passport (SHA-256 hash-bound approval).

Reuses Phase 7's canonical JSON serializer and SHA-256 helper (canon-v1.0).
Cryptographically binds deterministic technical facts ONLY (excludes non-authoritative
LLM narratives and mutable review/status fields).
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from tracewise.evidence_verification.canonical_serializer import canonicalize_mapping, sha256_hex


class PassportVerificationResult(BaseModel):
    package_id: str
    valid_integrity: bool
    approval_binding_valid: bool
    requires_fresh_review: bool
    stored_passport_hash: Optional[str] = None
    recomputed_passport_hash: str
    bound_passport_hash: Optional[str] = None
    canonical_version: str = "canon-v1.0"
    findings: List[str] = Field(default_factory=list)


def _as_plain_dict(val: Any) -> Any:
    if val is None:
        return None
    if hasattr(val, "model_dump"):
        return val.model_dump()
    return val


def build_canonical_passport_payload(pkg: Any) -> Dict[str, Any]:
    """Extract deterministic, order-invariant technical fields for SHA-256 passport commitment."""
    rec_int = _as_plain_dict(pkg.recommended_intervention)
    tourn = _as_plain_dict(getattr(pkg, "tournament_summary", None))
    rb = _as_plain_dict(getattr(pkg, "rollback_readiness", None))

    return {
        "canonical_version": "canon-v1.0",
        "package_id": pkg.package_id,
        "experiment_id": pkg.experiment_id,
        "workflow_id": pkg.workflow_id,
        "verified_root_cause": pkg.verified_root_cause,
        "diagnosis_status": pkg.diagnosis_status,
        "bayesian_posterior": round(float(pkg.bayesian_posterior), 8),
        "conformal_prediction_set": sorted(list(pkg.conformal_prediction_set)),
        "supporting_evidence_ids": sorted(list(pkg.supporting_evidence_ids)),
        "evidence_manifest_hash": pkg.provenance_and_integrity.evidence_manifest_hash,
        "evidence_gate_decision": pkg.provenance_and_integrity.evidence_gate_decision,
        "manifest_verified": bool(pkg.provenance_and_integrity.manifest_verified),
        "selected_recommendation": rec_int,
        "tournament_summary": tourn,
        "counterfactual_summary": pkg.expected_impact.model_dump(),
        "risks": list(pkg.risks),
        "side_effects": list(pkg.side_effects),
        "blast_radius": list(pkg.blast_radius),
        "preconditions": list(pkg.preconditions),
        "validation_procedure": list(pkg.validation_procedure),
        "acceptance_criteria": list(pkg.acceptance_criteria),
        "monitoring_requirements": list(pkg.monitoring_requirements),
        "rollback_triggers": list(pkg.rollback_triggers),
        "rollback_procedure": list(pkg.rollback_procedure),
        "rollback_readiness": rb,
        "execution_status_invariant": "NOT_EXECUTED",
    }


def compute_passport_hash(pkg: Any) -> str:
    """Compute canonical SHA-256 hex digest binding all deterministic package facts."""
    payload = build_canonical_passport_payload(pkg)
    return sha256_hex(canonicalize_mapping(payload))


def verify_passport_integrity(pkg: Any) -> PassportVerificationResult:
    """Verify stored passport_hash and human approval binding against recomputed SHA-256."""
    recomputed = compute_passport_hash(pkg)
    stored = getattr(pkg, "passport_hash", None)
    bound = getattr(pkg, "bound_passport_hash", None)
    invalidated = bool(getattr(pkg, "approval_invalidated", False))
    findings: List[str] = []

    valid_integrity = (stored is not None) and (stored == recomputed)
    if stored is None:
        findings.append("Missing stored passport_hash on package.")
    elif stored != recomputed:
        findings.append(
            f"Passport hash mismatch: stored={stored[:12]}... != recomputed={recomputed[:12]}... (package modified)."
        )

    approval_binding_valid = True
    requires_fresh_review = invalidated
    if bound is not None and bound != recomputed:
        approval_binding_valid = False
        requires_fresh_review = True
        findings.append(
            f"Prior human approval bound to hash {bound[:12]}... is INVALIDATED by modified hash {recomputed[:12]}..."
        )
    elif invalidated:
        approval_binding_valid = False
        findings.append("Previous human approval was invalidated by package modification; fresh review required.")

    return PassportVerificationResult(
        package_id=pkg.package_id,
        valid_integrity=valid_integrity,
        approval_binding_valid=approval_binding_valid,
        requires_fresh_review=requires_fresh_review,
        stored_passport_hash=stored,
        recomputed_passport_hash=recomputed,
        bound_passport_hash=bound,
        findings=findings,
    )
