"""Deterministic Remediation Approval Package builder."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List

from tracewise.remediation.assurance_passport import compute_passport_hash
from tracewise.remediation.catalogue_mapper import (
    build_playbook_for_hypothesis,
    build_recommended_intervention,
)
from tracewise.remediation.eligibility_validator import (
    validate_eligibility,
    validate_package_completeness,
)
from tracewise.remediation.rollback_simulator import evaluate_rollback_readiness
from tracewise.remediation.schemas import (
    ApprovalPackage,
    ApprovalStatus,
    GeneratePackageRequest,
    LlmNarrativeSection,
    MeasuredTelemetryEvidence,
    ProvenanceIntegritySummary,
    SimulationImpactEstimate,
)
from tracewise.remediation.tournament import run_remediation_tournament


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _extract_provenance_summary(req: GeneratePackageRequest) -> ProvenanceIntegritySummary:
    ev_rep = req.evidence_report or {}
    reh = req.rehearsal_report or {}
    id_val = ev_rep.get("id_validation") or {}
    prov_val = ev_rep.get("provenance_validation") or {}
    int_val = ev_rep.get("integrity_validation") or {}
    manifest_hash = reh.get("evidence_manifest_hash") or (ev_rep.get("manifest") or {}).get("manifest_hash")
    conformal_preserved = req.conformal_guarantee_preserved
    if conformal_preserved is None and "conformal_guarantee_preserved" in ev_rep:
        conformal_preserved = ev_rep.get("conformal_guarantee_preserved")

    return ProvenanceIntegritySummary(
        evidence_gate_decision=req.evidence_gate_decision,
        manifest_verified=bool(reh.get("manifest_verified", False) or (
            id_val.get("all_valid") and prov_val.get("all_verified") and int_val.get("valid")
        )),
        evidence_manifest_hash=manifest_hash,
        id_all_valid=id_val.get("all_valid") if id_val else None,
        provenance_all_verified=prov_val.get("all_verified") if prov_val else None,
        integrity_valid=int_val.get("valid") if int_val else None,
        conformal_guarantee_preserved=conformal_preserved,
    )


def _extract_simulation_impact(req: GeneratePackageRequest) -> SimulationImpactEstimate:
    reh = req.rehearsal_report or {}
    cf_res = reh.get("counterfactual_result") or {}
    safety = cf_res.get("safety_assessment") or {}
    comps = cf_res.get("metric_comparisons") or []
    key_changes: List[Dict[str, Any]] = [
        {
            "metric": c.get("metric"),
            "direction": c.get("direction"),
            "baseline_mean": c.get("baseline_mean"),
            "intervention_mean": c.get("intervention_mean"),
            "absolute_change": c.get("absolute_change"),
            "relative_change_pct": c.get("relative_change_pct"),
            "ci95_low": c.get("ci95_low"),
            "ci95_high": c.get("ci95_high"),
            "cohens_d": c.get("cohens_d"),
            "improved": c.get("improved"),
            "regressed": c.get("regressed"),
        }
        for c in comps
        if c.get("improved") or c.get("regressed")
    ]
    return SimulationImpactEstimate(
        simulation_version=str(reh.get("simulation_version") or "cf-sim-v1.0"),
        rehearsal_experiment_id=reh.get("experiment_id"),
        rehearsal_decision=str(reh.get("decision") or "NOT_RUN"),
        safety_verdict=safety.get("verdict"),
        n_repetitions=((cf_res.get("baseline_outcome") or {}).get("n_repetitions")),
        seed=reh.get("seed"),
        hard_violations=list(safety.get("hard_violations") or []),
        warnings=list(safety.get("warnings") or []),
        key_metric_changes=key_changes,
    )


def _extract_evidence_ids(req: GeneratePackageRequest) -> List[str]:
    ids: List[str] = []
    for r in req.evidence_records:
        eid = r.get("evidence_id")
        if isinstance(eid, str) and eid:
            ids.append(eid)
    if not ids and req.rehearsal_report:
        for eid in req.rehearsal_report.get("verified_evidence_ids") or []:
            if isinstance(eid, str) and eid:
                ids.append(eid)
    return list(dict.fromkeys(ids))


def build_approval_package(req: GeneratePackageRequest) -> ApprovalPackage:
    """Create a complete, deterministic, non-executing Remediation Approval Package."""
    now = _utc_now()
    pkg_id = f"PKG_{uuid.uuid4().hex[:10].upper()}"
    eligibility = validate_eligibility(req)

    provenance = _extract_provenance_summary(req)
    sim_impact = _extract_simulation_impact(req)
    evidence_ids = _extract_evidence_ids(req)
    measured = MeasuredTelemetryEvidence(
        source_label=req.data_source,
        sample_count=len(req.measured_samples),
        latest_sample=req.measured_samples[-1] if req.measured_samples else {},
        observed_anomalies=list(req.observed_anomalies),
        read_only_observations=list(req.read_only_observations),
    )

    if not eligibility.eligible:
        reason_text = "; ".join(eligibility.reasons)
        blocked_rb = evaluate_rollback_readiness(
            scenario_hypothesis=req.accepted_hypothesis or req.leading_hypothesis,
            intervention_id=None,
        )
        blocked_pkg = ApprovalPackage(
            package_id=pkg_id,
            experiment_id=req.experiment_id,
            workflow_id=req.workflow_id,
            incident_summary=(
                f"Experiment {req.experiment_id} blocked from actionable remediation recommendation. "
                f"Authoritative gates did not approve intervention: {reason_text}"
            ),
            verified_root_cause=None,
            diagnosis_status=req.diagnosis_status,
            bayesian_posterior=req.bayesian_posterior,
            conformal_prediction_set=list(req.conformal_prediction_set),
            supporting_evidence_ids=evidence_ids,
            provenance_and_integrity=provenance,
            recommended_intervention=None,
            technical_justification=(
                f"No remediation recommended because one or more mandatory safety/evidence gates failed: {reason_text}"
            ),
            expected_impact=sim_impact,
            risks=["Applying an unverified or unsupported remediation risks unnecessary outage or regression."],
            side_effects=[],
            blast_radius=[],
            preconditions=["Gather additional verified evidence or resolve failing safety gates before re-evaluating."],
            validation_procedure=[],
            acceptance_criteria=[],
            monitoring_requirements=["Continue read-only telemetry monitoring until root cause is verified."],
            rollback_triggers=[],
            rollback_procedure=[],
            measured_telemetry=measured,
            llm_narrative=LlmNarrativeSection(
                generated_by_model=req.llm_model_used,
                incident_narrative=req.llm_incident_narrative,
                justification_narrative=req.llm_justification_narrative,
            ),
            human_approver=None,
            created_at=now,
            updated_at=now,
            approval_status=ApprovalStatus.BLOCKED_INELIGIBLE,
            execution_status="NOT_EXECUTED",
            eligibility_reasons=eligibility.reasons,
            tournament_summary=None,
            rollback_readiness=blocked_rb.model_dump(),
        )
        blocked_pkg.passport_hash = compute_passport_hash(blocked_pkg)
        return blocked_pkg

    hyp = str(req.accepted_hypothesis)
    reh = req.rehearsal_report or {}
    int_id = str(reh["intervention_id"])
    pb = build_playbook_for_hypothesis(hyp)
    if pb is None:
        return ApprovalPackage(
            package_id=pkg_id,
            experiment_id=req.experiment_id,
            workflow_id=req.workflow_id,
            incident_summary=f"No grounded operational playbook available for {hyp}.",
            verified_root_cause=hyp,
            diagnosis_status=req.diagnosis_status,
            bayesian_posterior=req.bayesian_posterior,
            conformal_prediction_set=list(req.conformal_prediction_set),
            supporting_evidence_ids=evidence_ids,
            provenance_and_integrity=provenance,
            recommended_intervention=None,
            technical_justification=f"Blocked: no grounded playbook maps to hypothesis {hyp!r}.",
            expected_impact=sim_impact,
            measured_telemetry=measured,
            llm_narrative=LlmNarrativeSection(generated_by_model=req.llm_model_used),
            created_at=now,
            updated_at=now,
            approval_status=ApprovalStatus.INCOMPLETE_PACKAGE,
            execution_status="NOT_EXECUTED",
            eligibility_reasons=[f"No grounded playbook found for hypothesis {hyp!r}."],
        )

    risks = req.override_risks if req.override_risks is not None else list(pb.risks)
    validation_proc = (
        req.override_validation_procedure
        if req.override_validation_procedure is not None
        else list(pb.validation_procedure)
    )
    rollback_proc = (
        req.override_rollback_procedure
        if req.override_rollback_procedure is not None
        else list(pb.rollback_procedure)
    )
    completeness = validate_package_completeness(
        risks=risks,
        validation_procedure=validation_proc,
        acceptance_criteria=list(pb.acceptance_criteria),
        monitoring_requirements=list(pb.monitoring_requirements),
        rollback_triggers=list(pb.rollback_triggers),
        rollback_procedure=rollback_proc,
    )

    rec_int = build_recommended_intervention(hypothesis_id=hyp, intervention_id=int_id)
    approval_status = (
        ApprovalStatus.PENDING_HUMAN_APPROVAL
        if completeness.eligible
        else ApprovalStatus.INCOMPLETE_PACKAGE
    )

    summary_text = (
        f"Verified root cause '{hyp}' in experiment {req.experiment_id} "
        f"(Phase 4 P={req.bayesian_posterior:.4f}, Phase 5={req.diagnosis_status}, "
        f"Phase 7={req.evidence_gate_decision}, Phase 8={sim_impact.rehearsal_decision}). "
        f"Proposed remediation '{int_id}' requires human approval; execution status remains NOT_EXECUTED."
    )
    justification_text = (
        f"All deterministic gates passed for '{hyp}': singleton conformal set, verified SHA-256 manifest "
        f"({(provenance.evidence_manifest_hash or '')[:12]}...), and isolated CRN twin rehearsal "
        f"'{sim_impact.rehearsal_decision}' ({sim_impact.safety_verdict}). "
        f"{reh.get('decision_rationale') or ''}".strip()
    )

    # Run real matched-seed CRN Remediation Tournament & isolated Rollback Readiness check
    tourn_summary = run_remediation_tournament(
        scenario_hypothesis=hyp,
        diagnosis_status=req.diagnosis_status,
        evidence_gate_decision=req.evidence_gate_decision,
        manifest_verified=provenance.manifest_verified,
        seed=int(reh.get("seed") or 8801),
        n_repetitions=int(sim_impact.n_repetitions or 10),
    )
    rb_report = evaluate_rollback_readiness(
        scenario_hypothesis=hyp,
        intervention_id=int_id,
        parameters=rec_int.parameters,
        seed=int(reh.get("seed") or 8801),
        n_repetitions=int(sim_impact.n_repetitions or 10),
    )

    pkg = ApprovalPackage(
        package_id=pkg_id,
        experiment_id=req.experiment_id,
        workflow_id=req.workflow_id,
        incident_summary=summary_text,
        verified_root_cause=hyp,
        diagnosis_status=req.diagnosis_status,
        bayesian_posterior=req.bayesian_posterior,
        conformal_prediction_set=list(req.conformal_prediction_set),
        supporting_evidence_ids=evidence_ids,
        provenance_and_integrity=provenance,
        recommended_intervention=rec_int if completeness.eligible else None,
        technical_justification=justification_text,
        expected_impact=sim_impact,
        risks=risks,
        side_effects=list(pb.side_effects),
        blast_radius=list(pb.blast_radius),
        preconditions=list(pb.preconditions),
        validation_procedure=validation_proc,
        acceptance_criteria=list(pb.acceptance_criteria),
        monitoring_requirements=list(pb.monitoring_requirements),
        rollback_triggers=list(pb.rollback_triggers),
        rollback_procedure=rollback_proc,
        measured_telemetry=measured,
        llm_narrative=LlmNarrativeSection(
            generated_by_model=req.llm_model_used,
            incident_narrative=req.llm_incident_narrative,
            justification_narrative=req.llm_justification_narrative,
        ),
        human_approver=None,
        created_at=now,
        updated_at=now,
        approval_status=approval_status,
        execution_status="NOT_EXECUTED",
        eligibility_reasons=completeness.reasons,
        tournament_summary=tourn_summary.model_dump(),
        rollback_readiness=rb_report.model_dump(),
    )
    pkg.passport_hash = compute_passport_hash(pkg)
    return pkg
