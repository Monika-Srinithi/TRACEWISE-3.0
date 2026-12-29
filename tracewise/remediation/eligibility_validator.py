"""Deterministic eligibility & completeness validator for Level 02 approval packages."""

from __future__ import annotations

from typing import List, Optional

from tracewise.remediation.catalogue_mapper import is_intervention_eligible_for_hypothesis
from tracewise.remediation.schemas import EligibilityResult, GeneratePackageRequest


def validate_eligibility(req: GeneratePackageRequest) -> EligibilityResult:
    """Strictly gate actionable recommendation packages on Phases 5, 7, 8, and catalogue mapping."""
    reasons: List[str] = []

    # 1. Phase 5 conformal abstention gate
    if req.diagnosis_status != "ACCEPTED_KNOWN_DIAGNOSIS":
        reasons.append(
            f"Phase 5 diagnosis_status={req.diagnosis_status!r} is not eligible; "
            "requires 'ACCEPTED_KNOWN_DIAGNOSIS'."
        )

    hyp = req.accepted_hypothesis
    if not hyp or hyp == "NORMAL" or hyp.startswith("UNKNOWN::"):
        reasons.append(f"accepted_hypothesis={hyp!r} is not an actionable known fault.")

    # 2. Phase 7 evidence verification & integrity gate
    if req.evidence_gate_decision != "VERIFIED_DIAGNOSIS":
        reasons.append(
            f"Phase 7 evidence_gate_decision={req.evidence_gate_decision!r} is not eligible; "
            "requires 'VERIFIED_DIAGNOSIS'."
        )

    rehearsal = req.rehearsal_report or {}
    manifest_verified = bool(rehearsal.get("manifest_verified", False))
    manifest_hash = rehearsal.get("evidence_manifest_hash")
    if req.evidence_report:
        ev_id_ok = bool((req.evidence_report.get("id_validation") or {}).get("all_valid", False))
        ev_prov_ok = bool((req.evidence_report.get("provenance_validation") or {}).get("all_verified", False))
        ev_int_ok = bool((req.evidence_report.get("integrity_validation") or {}).get("valid", False))
        if not (ev_id_ok and ev_prov_ok and ev_int_ok):
            reasons.append(
                f"Phase 7 evidence sub-checks failed (id={ev_id_ok}, provenance={ev_prov_ok}, integrity={ev_int_ok})."
            )
        if not manifest_hash:
            manifest_hash = ((req.evidence_report.get("manifest") or {}).get("manifest_hash"))

    if not manifest_verified or not manifest_hash:
        reasons.append("Verified Phase 7 SHA-256 evidence manifest is required (rehearsal manifest_verified must be True).")

    # 3. Phase 8 counterfactual rehearsal & safety gate
    cf_decision = rehearsal.get("decision")
    if cf_decision != "REHEARSAL_APPROVED":
        reasons.append(
            f"Phase 8 rehearsal decision={cf_decision!r} is not eligible; requires 'REHEARSAL_APPROVED'."
        )

    safety_verdict = (
        ((rehearsal.get("counterfactual_result") or {}).get("safety_assessment") or {}).get("verdict")
    )
    if safety_verdict != "SAFE_IN_SIMULATION":
        reasons.append(
            f"Phase 8 safety verdict={safety_verdict!r} is not eligible; requires 'SAFE_IN_SIMULATION'."
        )

    # 4. Deterministic catalogue mapping check (excludes noop, aggressive flush, wrong target)
    int_id: Optional[str] = rehearsal.get("intervention_id")
    map_ok, map_err = is_intervention_eligible_for_hypothesis(hyp, int_id)
    if not map_ok and map_err:
        reasons.append(map_err)

    if reasons:
        return EligibilityResult(eligible=False, status="BLOCKED_INELIGIBLE", reasons=reasons)
    return EligibilityResult(eligible=True, status="ELIGIBLE", reasons=[])


def validate_package_completeness(
    *,
    risks: List[str],
    validation_procedure: List[str],
    acceptance_criteria: List[str],
    monitoring_requirements: List[str],
    rollback_triggers: List[str],
    rollback_procedure: List[str],
) -> EligibilityResult:
    """Verify every required risk, validation, and rollback section is present and non-empty."""
    missing: List[str] = []
    if not risks:
        missing.append("Missing required risks assessment.")
    if not validation_procedure:
        missing.append("Missing required validation procedure.")
    if not acceptance_criteria:
        missing.append("Missing required acceptance criteria.")
    if not monitoring_requirements:
        missing.append("Missing required monitoring requirements.")
    if not rollback_triggers:
        missing.append("Missing required rollback triggers.")
    if not rollback_procedure:
        missing.append("Missing required rollback procedure.")

    if missing:
        return EligibilityResult(eligible=False, status="INCOMPLETE_PACKAGE", reasons=missing)
    return EligibilityResult(eligible=True, status="ELIGIBLE", reasons=[])
