"""End-to-end counterfactual rehearsal controller."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Dict, List, Optional

from tracewise.counterfactual.baseline_runner import run_baseline
from tracewise.counterfactual.config import CounterfactualConfig, DEFAULT_CONFIG
from tracewise.counterfactual.counterfactual_analyzer import analyze_rehearsal
from tracewise.counterfactual.counterfactual_runtime import CounterfactualTwinRuntime
from tracewise.counterfactual.intervention_catalogue import INTERVENTION_BY_ID, INTERVENTION_CATALOGUE
from tracewise.counterfactual.intervention_executor import run_intervention
from tracewise.counterfactual.intervention_validator import validate_intervention_proposal
from tracewise.counterfactual.outcome_evaluator import evaluate_outcomes
from tracewise.counterfactual.safety_evaluator import evaluate_safety
from tracewise.counterfactual.schemas import (
    CounterfactualResult,
    InterventionDecision,
    InterventionDefinition,
    RehearsalReport,
    RehearsalRequest,
)
from tracewise.counterfactual.simulation_state import create_initial_state
from tracewise.evidence_verification.integrity_verifier import verify_integrity


class RehearsalController:
    """Orchestrates evidence-gated, isolated counterfactual fix rehearsal."""

    def __init__(
        self,
        config: CounterfactualConfig = DEFAULT_CONFIG,
        runtime: Optional[CounterfactualTwinRuntime] = None,
    ) -> None:
        self.config = config
        self.runtime = runtime or CounterfactualTwinRuntime(config=config)
        self.results: Dict[str, CounterfactualResult] = {}
        self.reports: Dict[str, RehearsalReport] = {}

    def plan_interventions(
        self,
        diagnosed_hypothesis: str,
        include_negative_control: bool = False,
    ) -> List[InterventionDefinition]:
        """List candidate interventions matching the diagnosed hypothesis."""
        candidates: List[InterventionDefinition] = []
        for item in INTERVENTION_CATALOGUE:
            if item.intervention_id == "INT_NEGATIVE_CONTROL_NOOP" and not include_negative_control:
                continue
            if diagnosed_hypothesis in item.supported_hypotheses:
                candidates.append(item)
        return candidates

    def rehearse(
        self,
        request: RehearsalRequest,
        *,
        allow_wrong_target_for_eval: bool = False,
    ) -> RehearsalReport:
        """Validate evidence & proposal, run matched-seed twin rehearsal, and return report."""
        experiment_id = f"cfexp_{uuid.uuid4().hex[:12]}"
        seed = request.seed if request.seed is not None else self.config.default_seed
        n_reps = request.n_repetitions if request.n_repetitions is not None else self.config.n_repetitions

        # 1. Phase 7 Evidence Manifest Verification Gate
        manifest_verified = False
        manifest_hash: Optional[str] = None
        verified_ids: List[str] = []

        if request.manifest is not None:
            manifest_hash = request.manifest.manifest_hash
            integrity = verify_integrity(
                records=request.evidence_records,
                manifest=request.manifest,
                expected_canonical_version="canon-v1.0",
            )
            manifest_verified = integrity.valid
            if not integrity.valid:
                report = RehearsalReport(
                    experiment_id=experiment_id,
                    investigation_id=request.investigation_id,
                    diagnosis_reference=request.diagnosed_hypothesis,
                    evidence_manifest_hash=manifest_hash,
                    verified_evidence_ids=[],
                    manifest_verified=False,
                    simulation_version=self.config.simulation_version,
                    seed=seed,
                    timestamp=datetime.now(timezone.utc).isoformat(),
                    intervention_id=request.intervention_id,
                    decision=InterventionDecision.INVALID_INTERVENTION,
                    decision_rationale=(
                        "Phase 7 EvidenceManifest integrity verification failed: "
                        + "; ".join(getattr(f, "detail", str(f)) for f in integrity.findings)
                    ),
                    counterfactual_result=None,
                )
                self.reports[experiment_id] = report
                return report
            verified_ids = [r.evidence_id for r in request.evidence_records]
        elif self.config.require_verified_manifest:
            report = RehearsalReport(
                experiment_id=experiment_id,
                investigation_id=request.investigation_id,
                diagnosis_reference=request.diagnosed_hypothesis,
                evidence_manifest_hash=None,
                verified_evidence_ids=[],
                manifest_verified=False,
                simulation_version=self.config.simulation_version,
                seed=seed,
                timestamp=datetime.now(timezone.utc).isoformat(),
                intervention_id=request.intervention_id,
                decision=InterventionDecision.INVALID_INTERVENTION,
                decision_rationale="Verified Phase 7 EvidenceManifest is required before rehearsal.",
                counterfactual_result=None,
            )
            self.reports[experiment_id] = report
            return report

        # 2. Proposal & Parameter Bounds Validation
        if request.diagnosis_status.value in (
            "UNKNOWN_OR_OUT_OF_MODEL",
            "INSUFFICIENT_EVIDENCE",
            "AMBIGUOUS_DIAGNOSIS",
            "NORMAL_OPERATION",
        ) or request.diagnosed_hypothesis in (None, "NORMAL") or (
            request.diagnosed_hypothesis and request.diagnosed_hypothesis.startswith("UNKNOWN::")
        ):
            report = RehearsalReport(
                experiment_id=experiment_id,
                investigation_id=request.investigation_id,
                diagnosis_reference=request.diagnosed_hypothesis,
                evidence_manifest_hash=manifest_hash,
                verified_evidence_ids=verified_ids,
                manifest_verified=manifest_verified,
                simulation_version=self.config.simulation_version,
                seed=seed,
                timestamp=datetime.now(timezone.utc).isoformat(),
                intervention_id=request.intervention_id,
                decision=InterventionDecision.UNSUPPORTED_DIAGNOSIS,
                decision_rationale=(
                    f"Diagnosis '{request.diagnosed_hypothesis}' with status "
                    f"'{request.diagnosis_status.value}' is not eligible for intervention rehearsal."
                ),
                counterfactual_result=None,
            )
            self.reports[experiment_id] = report
            return report

        validation = validate_intervention_proposal(
            diagnosed_hypothesis=request.diagnosed_hypothesis,
            diagnosis_status=request.diagnosis_status,
            evidence_gate_decision=request.evidence_gate_decision,
            intervention_id=request.intervention_id,
            parameters=request.intervention_parameters,
            allow_wrong_target_for_eval=allow_wrong_target_for_eval,
        )
        if not validation.valid:
            reject_decision = (
                InterventionDecision.UNSUPPORTED_DIAGNOSIS
                if request.evidence_gate_decision.value != "VERIFIED_DIAGNOSIS"
                else InterventionDecision.INVALID_INTERVENTION
            )
            report = RehearsalReport(
                experiment_id=experiment_id,
                investigation_id=request.investigation_id,
                diagnosis_reference=request.diagnosed_hypothesis,
                evidence_manifest_hash=manifest_hash,
                verified_evidence_ids=verified_ids,
                manifest_verified=manifest_verified,
                simulation_version=self.config.simulation_version,
                seed=seed,
                timestamp=datetime.now(timezone.utc).isoformat(),
                intervention_id=request.intervention_id,
                decision=reject_decision,
                decision_rationale=validation.reason or "Intervention proposal rejected.",
                counterfactual_result=None,
            )
            self.reports[experiment_id] = report
            return report

        merged_params = dict(validation.merged_parameters or {})

        # 3. Isolated Baseline & Counterfactual Simulation
        baseline_state = create_initial_state(request.diagnosed_hypothesis)
        baseline_outcome = run_baseline(
            runtime=self.runtime,
            baseline_state=baseline_state,
            base_seed=seed,
            n_repetitions=n_reps,
        )
        _, intervention_outcome = run_intervention(
            runtime=self.runtime,
            baseline_state=baseline_state,
            intervention_id=request.intervention_id,
            parameters=merged_params,
            base_seed=seed,
            n_repetitions=n_reps,
        )

        # 4. Statistical Comparison & Safety Evaluation
        comparisons = evaluate_outcomes(
            baseline=baseline_outcome,
            intervention=intervention_outcome,
            config=self.config,
        )
        normal_fp = self.runtime.model.fingerprints.get("NORMAL")
        normal_means: Dict[str, float] = {}
        if normal_fp is not None:
            for feat in self.runtime.feature_names:
                med = float(self.runtime.model.normal_medians.get(feat, 0.0))
                scale = float(self.runtime.model.normal_scales.get(feat, 1.0))
                normal_means[feat] = med + float(normal_fp.mean.get(feat, 0.0)) * scale

        safety = evaluate_safety(
            comparisons=comparisons,
            n_repetitions=n_reps,
            config=self.config,
            normal_means=normal_means,
        )
        decision, rationale = analyze_rehearsal(
            comparisons=comparisons,
            safety=safety,
            scenario_hypothesis=request.diagnosed_hypothesis,
            intervention_id=request.intervention_id,
            config=self.config,
        )

        cf_result = CounterfactualResult(
            experiment_id=experiment_id,
            simulation_version=self.config.simulation_version,
            seed=seed,
            scenario_hypothesis=request.diagnosed_hypothesis,
            intervention_id=request.intervention_id,
            baseline_outcome=baseline_outcome,
            intervention_outcome=intervention_outcome,
            metric_comparisons=comparisons,
            safety_assessment=safety,
        )
        report = RehearsalReport(
            experiment_id=experiment_id,
            investigation_id=request.investigation_id,
            diagnosis_reference=request.diagnosed_hypothesis,
            evidence_manifest_hash=manifest_hash,
            verified_evidence_ids=verified_ids,
            manifest_verified=manifest_verified,
            simulation_version=self.config.simulation_version,
            seed=seed,
            timestamp=datetime.now(timezone.utc).isoformat(),
            intervention_id=request.intervention_id,
            decision=decision,
            decision_rationale=rationale,
            counterfactual_result=cf_result,
        )
        self.results[experiment_id] = cf_result
        self.reports[experiment_id] = report
        return report
