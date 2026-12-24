"""Controlled Phase 7 evaluation across valid, tampered, provenance, necessity, and unknown cases."""

from __future__ import annotations

import math
import time
from collections import Counter
from typing import Any, Dict, List, Tuple

import numpy as np

from tracewise.abstention.abstention_gate import VerifiedDiagnosisGate
from tracewise.evidence_verification.config import VerificationConfig
from tracewise.evidence_verification.hash_commitment import build_manifest
from tracewise.evidence_verification.schemas import (
    EvidenceGateDecision,
    EvidenceRecord,
    EvidenceVerificationRequest,
    NecessityClass,
)
from tracewise.evidence_verification.verification_controller import (
    VerificationController,
    records_from_investigation,
)
from tracewise.investigation.config import InvestigationConfig
from tracewise.investigation.evaluation import make_partial_initial_fv
from tracewise.investigation.evidence_integrator import integrate_observation
from tracewise.investigation.investigation_controller import InvestigationController
from tracewise.investigation.investigation_planner import InvestigationPlanner
from tracewise.investigation.read_only_connectors import ReplayReadOnlyConnector
from tracewise.twin.feature_extractor import FeatureExtractor
from tracewise.twin.fingerprint_model import TwinFingerprintModel
from tracewise.twin.schemas import ExperimentTelemetryRecord


def _wilson_ci(successes: int, total: int, z: float = 1.96) -> Tuple[float, float]:
    if total == 0:
        return (0.0, 0.0)
    p = successes / total
    denom = 1.0 + z * z / total
    center = (p + z * z / (2.0 * total)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + z * z / (4.0 * total)) / total)) / denom
    return (round(max(0.0, center - half), 4), round(min(1.0, center + half), 4))


def evaluate_phase7(
    *,
    model: TwinFingerprintModel,
    gate: VerifiedDiagnosisGate,
    known_eval: List[ExperimentTelemetryRecord],
    unknown_eval: List[ExperimentTelemetryRecord],
    config: VerificationConfig | None = None,
) -> Dict[str, Any]:
    cfg = config or VerificationConfig()
    inv_cfg = InvestigationConfig()
    fe = FeatureExtractor(feature_version=model.feature_version, sample_interval_sec=0.3)
    planner = InvestigationPlanner(model, config=inv_cfg)
    verifier = VerificationController(model=model, registry=None, config=cfg)

    gate_counts = Counter()
    necessity_counts = Counter()
    latencies_ms: List[float] = []
    valid_id_ok = 0
    valid_prov_ok = 0
    valid_hash_ok = 0
    false_integrity_fail = 0
    rejected_count = 0

    known_requests: List[Tuple[ExperimentTelemetryRecord, EvidenceVerificationRequest]] = []

    for idx, rec in enumerate(known_eval):
        inv_id = f"INV_EVL_{idx:04d}"
        full_fv = fe.extract(rec.samples, normal_medians=model.normal_medians)
        init_fv = make_partial_initial_fv(full_fv)
        ctrl = InvestigationController(
            gate=gate, planner=planner, connector=ReplayReadOnlyConnector(full_fv), config=inv_cfg
        )
        inv_res = ctrl.run_investigation(init_fv, selection_policy="cost_aware_ig", seed=9000 + idx)
        ev_recs = records_from_investigation(inv_id, inv_res)
        if not ev_recs:
            continue

        actual_fv = init_fv.model_copy(deep=True)
        for st in inv_res.steps:
            actual_fv, _ = integrate_observation(actual_fv, st.observation)

        manifest = build_manifest(investigation_id=inv_id, records=ev_recs)
        req = EvidenceVerificationRequest(
            investigation_id=inv_id,
            evidence_records=ev_recs,
            feature_vector=actual_fv,
            diagnosis_response=inv_res.final_verified_response,
            conformal_guarantee_preserved=inv_res.conformal_guarantee_preserved,
            manifest=manifest,
        )
        known_requests.append((rec, req))

        t0 = time.perf_counter()
        rep = verifier.verify(req, persist=False)
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)

        gate_counts[rep.gate_decision.value] += 1
        if rep.id_validation.all_valid:
            valid_id_ok += 1
        if rep.provenance_validation.all_verified:
            valid_prov_ok += 1
        if rep.integrity_validation.valid:
            valid_hash_ok += 1
        else:
            false_integrity_fail += 1
        for item in rep.necessity_analysis.items:
            necessity_counts[item.classification.value] += 1

    # Synthetic mutation suite (kept distinct from real operational observations)
    n_mut = min(20, len(known_requests))
    tamper_detected = 0
    dup_detected = 0
    prov_fail_detected = 0

    for i in range(n_mut):
        _, base_req = known_requests[i]
        # 1. Tampered observation value after manifest creation
        tampered_recs = [r.model_copy(deep=True) for r in base_req.evidence_records]
        tampered_recs[0].value = (tampered_recs[0].value or 0.0) + 99.5
        t_rep = verifier.verify(
            base_req.model_copy(update={"evidence_records": tampered_recs}), persist=False
        )
        if t_rep.gate_decision == EvidenceGateDecision.EVIDENCE_INTEGRITY_FAILURE:
            tamper_detected += 1
            rejected_count += 1

        # 2. Duplicate evidence ID
        dup_recs = [r.model_copy(deep=True) for r in base_req.evidence_records]
        dup_recs.append(dup_recs[0].model_copy(deep=True))
        d_rep = verifier.verify(
            base_req.model_copy(update={"evidence_records": dup_recs}), persist=False
        )
        if d_rep.gate_decision == EvidenceGateDecision.EVIDENCE_ID_FAILURE:
            dup_detected += 1
            rejected_count += 1

        # 3. Invalid provenance (mismatched metric_name)
        bad_prov_recs = [r.model_copy(deep=True) for r in base_req.evidence_records]
        bad_prov_recs[0].metric_name = "tampered_metric_name"
        p_rep = verifier.verify(
            base_req.model_copy(update={"evidence_records": bad_prov_recs}), persist=False
        )
        if p_rep.gate_decision == EvidenceGateDecision.EVIDENCE_PROVENANCE_FAILURE:
            prov_fail_detected += 1
            rejected_count += 1

    # Unknown-fault preservation
    unk_false_accept = 0
    unk_decisions = Counter()
    for idx, rec in enumerate(unknown_eval):
        inv_id = f"INV_UNK_{idx:04d}"
        full_fv = fe.extract(rec.samples, normal_medians=model.normal_medians)
        init_fv = make_partial_initial_fv(full_fv)
        ctrl = InvestigationController(
            gate=gate, planner=planner, connector=ReplayReadOnlyConnector(full_fv), config=inv_cfg
        )
        inv_res = ctrl.run_investigation(init_fv, selection_policy="cost_aware_ig", seed=9500 + idx)
        ev_recs = records_from_investigation(inv_id, inv_res)
        manifest = build_manifest(investigation_id=inv_id, records=ev_recs)
        u_rep = verifier.verify(
            EvidenceVerificationRequest(
                investigation_id=inv_id,
                evidence_records=ev_recs,
                feature_vector=full_fv,
                diagnosis_response=inv_res.final_verified_response,
                conformal_guarantee_preserved=inv_res.conformal_guarantee_preserved,
                manifest=manifest,
            ),
            persist=False,
        )
        unk_decisions[u_rep.gate_decision.value] += 1
        if u_rep.gate_decision == EvidenceGateDecision.VERIFIED_DIAGNOSIS:
            unk_false_accept += 1

    n_valid = len(known_requests)
    return {
        "known_valid_n": n_valid,
        "id_validation_accuracy": round(valid_id_ok / n_valid, 4) if n_valid else 0.0,
        "provenance_verification_accuracy": round(valid_prov_ok / n_valid, 4) if n_valid else 0.0,
        "hash_manifest_verification_accuracy": round(valid_hash_ok / n_valid, 4) if n_valid else 0.0,
        "false_integrity_failure_rate": round(false_integrity_fail / n_valid, 4) if n_valid else 0.0,
        "gate_decision_distribution_known": dict(gate_counts),
        "necessity_classification_distribution": dict(necessity_counts),
        "mean_verification_latency_ms": round(float(np.mean(latencies_ms)), 3) if latencies_ms else 0.0,
        "synthetic_mutation_suite": {
            "n_per_type": n_mut,
            "tampering_detection_rate": round(tamper_detected / n_mut, 4),
            "tampering_wilson_95ci": list(_wilson_ci(tamper_detected, n_mut)),
            "duplicate_id_detection_rate": round(dup_detected / n_mut, 4),
            "invalid_provenance_detection_rate": round(prov_fail_detected / n_mut, 4),
            "total_rejected_mutated_records": rejected_count,
        },
        "unknown_fault_preservation": {
            "n": len(unknown_eval),
            "unknown_false_acceptance_rate": round(unk_false_accept / len(unknown_eval), 4),
            "gate_decisions": dict(unk_decisions),
        },
    }
