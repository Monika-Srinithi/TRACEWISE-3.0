"""Coordinates the full Phase 7 evidence verification workflow."""

from __future__ import annotations

from typing import List, Optional

from tracewise.diagnosis.bayesian_engine import BayesianDiagnosisEngine
from tracewise.evidence_verification.config import VerificationConfig
from tracewise.evidence_verification.evidence_gate import evaluate_evidence_gate
from tracewise.evidence_verification.evidence_id_validator import validate_evidence_ids
from tracewise.evidence_verification.evidence_registry import (
    DuplicateCommitmentError,
    EvidenceRegistry,
)
from tracewise.evidence_verification.hash_commitment import build_manifest
from tracewise.evidence_verification.integrity_verifier import verify_integrity
from tracewise.evidence_verification.necessity_analyzer import analyze_necessity
from tracewise.evidence_verification.provenance_verifier import verify_provenance
from tracewise.evidence_verification.schemas import (
    EvidenceManifest,
    EvidenceRecord,
    EvidenceVerificationRequest,
    VerificationReport,
)
from tracewise.investigation.query_catalogue import QUERY_BY_ID
from tracewise.investigation.schemas import InvestigationResult
from tracewise.twin.fingerprint_model import TwinFingerprintModel


def records_from_investigation(
    investigation_id: str,
    inv_result: InvestigationResult,
) -> List[EvidenceRecord]:
    """Convert Phase 6 InvestigationResult steps into Phase 7 EvidenceRecord items."""
    records: List[EvidenceRecord] = []
    for st in inv_result.steps:
        obs = st.observation
        q_def = QUERY_BY_ID.get(obs.query_id)
        records.append(
            EvidenceRecord(
                evidence_id=obs.evidence_id,
                investigation_id=investigation_id,
                query_id=obs.query_id,
                source_service=q_def.target_service if q_def else "unknown",
                source_id=obs.source_id,
                metric_name=obs.metric_name,
                target_feature_name=obs.target_feature_name,
                value=obs.value,
                observation_timestamp=obs.observation_timestamp,
                window_start=obs.window_start,
                window_end=obs.window_end,
                data_version=obs.data_version,
                overlap_group=obs.overlap_group,
                statistically_integrated=obs.statistically_integrated,
                is_duplicate=obs.is_duplicate,
                is_overlapping=obs.is_overlapping,
            )
        )
    return records


class VerificationController:
    """Runs ID validation, provenance, commitment/integrity, necessity, and gate."""

    def __init__(
        self,
        *,
        model: TwinFingerprintModel,
        registry: Optional[EvidenceRegistry] = None,
        config: Optional[VerificationConfig] = None,
    ) -> None:
        self.cfg = config or VerificationConfig()
        self.model = model
        self.bayesian_engine = BayesianDiagnosisEngine(model)
        self.registry = registry

    def commit_records(
        self,
        *,
        investigation_id: str,
        records: List[EvidenceRecord],
        persist: bool = True,
    ) -> EvidenceManifest:
        manifest = build_manifest(
            investigation_id=investigation_id,
            records=records,
            canonical_version=self.cfg.canonical_version,
            commitment_version=self.cfg.commitment_version,
        )
        if persist and self.registry is not None:
            self.registry.save_manifest_and_records(records=records, manifest=manifest)
        return manifest

    def verify(
        self,
        req: EvidenceVerificationRequest,
        *,
        persist: bool = True,
    ) -> VerificationReport:
        id_res = validate_evidence_ids(
            req.evidence_records,
            expected_investigation_id=req.investigation_id,
        )
        prov_res = verify_provenance(
            req.evidence_records,
            expected_investigation_id=req.investigation_id,
        )

        # Use supplied manifest (or registry manifest) if present; otherwise create fresh commitment
        manifest: Optional[EvidenceManifest] = req.manifest
        if manifest is None and self.registry is not None:
            manifest = self.registry.get_manifest(req.investigation_id)
        if manifest is None:
            manifest = build_manifest(
                investigation_id=req.investigation_id,
                records=req.evidence_records,
                canonical_version=self.cfg.canonical_version,
                commitment_version=self.cfg.commitment_version,
            )
            if persist and self.registry is not None and id_res.all_valid:
                try:
                    self.registry.save_manifest_and_records(
                        records=req.evidence_records, manifest=manifest
                    )
                except DuplicateCommitmentError:
                    pass

        int_res = verify_integrity(
            records=req.evidence_records,
            manifest=manifest,
            expected_canonical_version=self.cfg.canonical_version,
        )

        nec_res = analyze_necessity(
            records=req.evidence_records,
            full_fv=req.feature_vector,
            bayesian_engine=self.bayesian_engine,
            config=self.cfg,
        )

        gate_eval = evaluate_evidence_gate(
            id_validation=id_res,
            provenance_validation=prov_res,
            integrity_validation=int_res,
            necessity_analysis=nec_res,
            diagnosis_response=req.diagnosis_response,
            min_verified_records=self.cfg.min_verified_records,
        )

        report = VerificationReport(
            investigation_id=req.investigation_id,
            verifier_version=self.cfg.verifier_version,
            gate_decision=gate_eval.decision,
            decision_rationale=gate_eval.rationale,
            accepted_hypothesis=gate_eval.accepted_hypothesis,
            diagnosis_status=req.diagnosis_response.decision_status,
            conformal_guarantee_preserved=req.conformal_guarantee_preserved,
            id_validation=id_res,
            provenance_validation=prov_res,
            integrity_validation=int_res,
            necessity_analysis=nec_res,
            manifest=manifest,
        )
        if persist and self.registry is not None:
            self.registry.record_verification(report)
        return report
