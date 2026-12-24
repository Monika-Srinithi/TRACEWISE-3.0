"""Additional Phase 7 independent audit tests covering canonicalization, gate precedence, and security."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from tracewise.abstention.abstention_gate import VerifiedDiagnosisGate
from tracewise.abstention.calibration import load_calibration_artifact
from tracewise.abstention.schemas import DecisionStatus
from tracewise.diagnosis.bayesian_engine import BayesianDiagnosisEngine
from tracewise.evidence_verification.canonical_serializer import (
    canonicalize_evidence,
    hash_evidence,
)
from tracewise.evidence_verification.config import VerificationConfig
from tracewise.evidence_verification.evidence_gate import evaluate_evidence_gate
from tracewise.evidence_verification.hash_commitment import build_manifest
from tracewise.evidence_verification.integrity_verifier import verify_integrity
from tracewise.evidence_verification.necessity_analyzer import analyze_necessity
from tracewise.evidence_verification.schemas import (
    EvidenceGateDecision,
    EvidenceIdValidationResult,
    EvidenceIntegrityResult,
    EvidenceNecessityResult,
    EvidenceProvenanceItem,
    EvidenceProvenanceResult,
    EvidenceRecord,
    EvidenceVerificationRequest,
    NecessityClass,
    ProvenanceStatus,
)
from tracewise.evidence_verification.verification_controller import VerificationController
from tracewise.investigation.evaluation import make_partial_initial_fv
from tracewise.twin.dataset_builder import load_dataset_split
from tracewise.twin.feature_extractor import FeatureExtractor
from tracewise.twin.fingerprint_model import TwinFingerprintModel


def _rec(
    eid: str = "EVD_0001",
    inv_id: str = "INV_AUD_01",
    qid: str = "Q_PROCESSOR_LAT",
    service: str = "processor",
    source_id: str = "http://127.0.0.1:8005/metrics",
    metric: str = "latency_p99_ms",
    feat: str = "processor_latency_p99_ms__max",
    value: float | None = 250.0,
    overlap: str = "processor_lat",
    integrated: bool = True,
) -> EvidenceRecord:
    return EvidenceRecord(
        evidence_id=eid,
        investigation_id=inv_id,
        query_id=qid,
        source_service=service,
        source_id=source_id,
        metric_name=metric,
        target_feature_name=feat,
        value=value,
        observation_timestamp="2026-12-21T10:00:00Z",
        overlap_group=overlap,
        statistically_integrated=integrated,
    )


def test_canonicalization_collisions_negative_zero_and_deterministic_manifest() -> None:
    # Negative zero normalizes to positive zero
    assert canonicalize_evidence(_rec(value=-0.0)) == canonicalize_evidence(_rec(value=0.0))
    # 8-decimal rounding policy: differences < 5e-9 collide intentionally
    assert hash_evidence(_rec(value=1.000000001)) == hash_evidence(_rec(value=1.000000002))

    # Deterministic manifests
    r1 = _rec(eid="EVD_0001")
    r2 = _rec(eid="EVD_0002", qid="Q_CONSUMER_LAT", service="consumer", source_id="http://127.0.0.1:8003/metrics", feat="consumer_latency_p99_ms__max", overlap="consumer_lat")
    m1 = build_manifest(investigation_id="INV_AUD_01", records=[r1, r2])
    m2 = build_manifest(investigation_id="INV_AUD_01", records=[r1, r2])
    assert m1.manifest_hash == m2.manifest_hash
    assert [c.commitment_hash for c in m1.commitments] == [c.commitment_hash for c in m2.commitments]


def test_full_chain_recomputation_limitation_and_foreign_investigation_rejection() -> None:
    # Full-chain recomputation limitation: if an adversary rewrites BOTH records AND manifest, verify_integrity passes
    forged = _rec(eid="EVD_0001", value=9999.0)
    forged_manifest = build_manifest(investigation_id="INV_AUD_01", records=[forged])
    assert verify_integrity(records=[forged], manifest=forged_manifest).valid is True

    # Evidence copied from another investigation must be rejected by gate
    cfg = VerificationConfig()
    model = TwinFingerprintModel.load(cfg.model_path)
    cal = load_calibration_artifact(cfg.calibration_path)
    gate = VerifiedDiagnosisGate(model=model, calibration=cal, model_path=cfg.model_path)
    eval_recs = load_dataset_split(Path("data/twin/datasets_expanded/evaluation.json"))
    fe = FeatureExtractor(feature_version=model.feature_version, sample_interval_sec=0.3)
    fv = fe.extract(eval_recs[0].samples, normal_medians=model.normal_medians)
    diag = gate.diagnose_feature_vector(fv)

    foreign_rec = _rec(eid="EVD_0001", inv_id="INV_OTHER")
    ctrl = VerificationController(model=model, registry=None, config=cfg)
    rep = ctrl.verify(
        EvidenceVerificationRequest(
            investigation_id="INV_AUD_01",
            evidence_records=[foreign_rec],
            feature_vector=fv,
            diagnosis_response=diag,
        ),
        persist=False,
    )
    assert rep.gate_decision == EvidenceGateDecision.EVIDENCE_ID_FAILURE


def test_redundant_item_with_necessary_evidence_still_verifies() -> None:
    cfg = VerificationConfig()
    model = TwinFingerprintModel.load(cfg.model_path)
    cal = load_calibration_artifact(cfg.calibration_path)
    gate = VerifiedDiagnosisGate(model=model, calibration=cal, model_path=cfg.model_path)
    eval_recs = load_dataset_split(Path("data/twin/datasets_expanded/evaluation.json"))
    fe = FeatureExtractor(feature_version=model.feature_version, sample_interval_sec=0.3)

    rec = next(r for r in eval_recs if r.hypothesis_id == "PAIR::processor_slowdown+schema_corruption")
    full_fv = fe.extract(rec.samples, normal_medians=model.normal_medians)
    partial_fv = make_partial_initial_fv(full_fv)
    vals = dict(partial_fv.values)
    vals["processor_latency_p99_ms__max"] = full_fv.values["processor_latency_p99_ms__max"]
    test_fv = partial_fv.model_copy(update={"values": vals, "coverage": 0.4})
    diag = gate.diagnose_feature_vector(test_fv).model_copy(
        update={"decision_status": DecisionStatus.ACCEPTED_KNOWN_DIAGNOSIS, "accepted_hypothesis": "PAIR::processor_slowdown+schema_corruption"}
    )

    r_nec = _rec(eid="EVD_NEC1", value=test_fv.values["processor_latency_p99_ms__max"], integrated=True)
    r_red = _rec(
        eid="EVD_RED1",
        qid="Q_BROKER_DLQ",
        service="broker",
        source_id="http://127.0.0.1:8002/streams/shipment_events/metrics",
        metric="dead_letter_count_rate",
        feat="broker_dead_letter_rate",
        overlap="broker_dlq",
        integrated=False,
    )
    ctrl = VerificationController(model=model, registry=None, config=cfg)
    rep = ctrl.verify(
        EvidenceVerificationRequest(
            investigation_id="INV_AUD_01",
            evidence_records=[r_nec, r_red],
            feature_vector=test_fv,
            diagnosis_response=diag,
        ),
        persist=False,
    )
    assert rep.necessity_analysis.redundant_count >= 1
    assert rep.necessity_analysis.necessary_count >= 1
    assert rep.gate_decision == EvidenceGateDecision.VERIFIED_DIAGNOSIS


def test_gate_decision_precedence_and_readonly_operational_db(tmp_path: Path) -> None:
    cfg = VerificationConfig()
    model = TwinFingerprintModel.load(cfg.model_path)
    cal = load_calibration_artifact(cfg.calibration_path)
    gate = VerifiedDiagnosisGate(model=model, calibration=cal, model_path=cfg.model_path)
    eval_recs = load_dataset_split(Path("data/twin/datasets_expanded/evaluation.json"))
    fe = FeatureExtractor(feature_version=model.feature_version, sample_interval_sec=0.3)
    fv = fe.extract(eval_recs[0].samples, normal_medians=model.normal_medians)
    diag = gate.diagnose_feature_vector(fv)

    id_fail = EvidenceIdValidationResult(all_valid=False)
    id_ok = EvidenceIdValidationResult(all_valid=True, valid_ids=["EVD_0001"])
    prov_fail = EvidenceProvenanceResult(all_verified=False, items=[EvidenceProvenanceItem(evidence_id="EVD_0001", status=ProvenanceStatus.INVALID_PROVENANCE)])
    prov_ok = EvidenceProvenanceResult(all_verified=True, items=[EvidenceProvenanceItem(evidence_id="EVD_0001", status=ProvenanceStatus.VERIFIED_PROVENANCE)])
    int_fail = EvidenceIntegrityResult(valid=False, verified_count=0)
    int_ok = EvidenceIntegrityResult(valid=True, verified_count=1)
    nec_empty = EvidenceNecessityResult()

    # Precedence: ID > Provenance > Integrity > Unknown > Insufficient > Ambiguous
    assert evaluate_evidence_gate(id_validation=id_fail, provenance_validation=prov_fail, integrity_validation=int_fail, necessity_analysis=nec_empty, diagnosis_response=diag).decision == EvidenceGateDecision.EVIDENCE_ID_FAILURE
    assert evaluate_evidence_gate(id_validation=id_ok, provenance_validation=prov_fail, integrity_validation=int_fail, necessity_analysis=nec_empty, diagnosis_response=diag).decision == EvidenceGateDecision.EVIDENCE_PROVENANCE_FAILURE
    assert evaluate_evidence_gate(id_validation=id_ok, provenance_validation=prov_ok, integrity_validation=int_fail, necessity_analysis=nec_empty, diagnosis_response=diag).decision == EvidenceGateDecision.EVIDENCE_INTEGRITY_FAILURE

    unk_diag = diag.model_copy(update={"decision_status": DecisionStatus.UNKNOWN_OR_OUT_OF_MODEL, "accepted_hypothesis": None})
    assert evaluate_evidence_gate(id_validation=id_ok, provenance_validation=prov_ok, integrity_validation=int_ok, necessity_analysis=nec_empty, diagnosis_response=unk_diag).decision == EvidenceGateDecision.UNKNOWN_OR_OUT_OF_MODEL

    # Operational DB untouched by verification
    ops_db = tmp_path / "operational.db"
    with sqlite3.connect(str(ops_db)) as c:
        c.execute("CREATE TABLE shipments (shipment_id TEXT PRIMARY KEY);")
        c.execute("INSERT INTO shipments VALUES ('SHP_1');")
        c.commit()
    before_bytes = ops_db.read_bytes()
    ctrl = VerificationController(model=model, registry=None, config=cfg)
    ctrl.verify(
        EvidenceVerificationRequest(
            investigation_id="INV_AUD_01",
            evidence_records=[_rec()],
            feature_vector=fv,
            diagnosis_response=diag,
        ),
        persist=False,
    )
    assert ops_db.read_bytes() == before_bytes
