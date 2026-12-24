"""Comprehensive unit, integrity, necessity, registry, API, and isolation tests for Phase 7."""

from __future__ import annotations

import inspect
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tracewise.abstention.abstention_gate import VerifiedDiagnosisGate
from tracewise.abstention.calibration import load_calibration_artifact
from tracewise.abstention.schemas import DecisionStatus, VerifiedDiagnosisResponse
from tracewise.diagnosis.bayesian_engine import BayesianDiagnosisEngine
from tracewise.evidence_verification import (
    canonical_serializer,
    config,
    evidence_gate,
    evidence_id_validator,
    evidence_registry,
    hash_commitment,
    inference_service,
    integrity_verifier,
    necessity_analyzer,
    provenance_verifier,
    verification_controller,
)
from tracewise.evidence_verification.canonical_serializer import (
    canonicalize_evidence,
    hash_evidence,
)
from tracewise.evidence_verification.config import VerificationConfig
from tracewise.evidence_verification.evidence_gate import evaluate_evidence_gate
from tracewise.evidence_verification.evidence_id_validator import validate_evidence_ids
from tracewise.evidence_verification.evidence_registry import (
    DuplicateCommitmentError,
    EvidenceRegistry,
)
from tracewise.evidence_verification.hash_commitment import build_manifest
from tracewise.evidence_verification.inference_service import create_app
from tracewise.evidence_verification.integrity_verifier import verify_integrity
from tracewise.evidence_verification.necessity_analyzer import analyze_necessity
from tracewise.evidence_verification.provenance_verifier import verify_provenance
from tracewise.evidence_verification.schemas import (
    EvidenceGateDecision,
    EvidenceRecord,
    EvidenceVerificationRequest,
    NecessityClass,
    ProvenanceStatus,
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
from tracewise.twin.dataset_builder import load_dataset_split
from tracewise.twin.feature_extractor import FeatureExtractor
from tracewise.twin.fingerprint_model import TwinFingerprintModel


def _make_record(
    *,
    eid: str = "EVD_0001",
    inv_id: str = "INV_TEST_01",
    qid: str = "Q_PROCESSOR_LAT",
    service: str = "processor",
    source_id: str = "http://127.0.0.1:8005/metrics",
    metric: str = "latency_p99_ms",
    feat: str = "processor_latency_p99_ms__max",
    value: float | None = 320.0,
    ts: str = "2026-12-21T10:00:00Z",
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
        observation_timestamp=ts,
        window_start="2026-12-21T09:59:50Z",
        window_end=ts,
        overlap_group=overlap,
        statistically_integrated=integrated,
    )


def test_evidence_id_and_provenance_validation() -> None:
    r_ok = _make_record()
    res = validate_evidence_ids([r_ok], expected_investigation_id="INV_TEST_01")
    assert res.all_valid is True

    # Duplicate ID
    res_dup = validate_evidence_ids([r_ok, r_ok], expected_investigation_id="INV_TEST_01")
    assert res_dup.all_valid is False

    # Missing / malformed ID
    res_bad = validate_evidence_ids([_make_record(eid="")], expected_investigation_id="INV_TEST_01")
    assert res_bad.all_valid is False

    # Invalid query ID
    res_q = validate_evidence_ids([_make_record(qid="Q_UNKNOWN")], expected_investigation_id="INV_TEST_01")
    assert res_q.all_valid is False

    # Invalid timestamp
    res_ts = validate_evidence_ids([_make_record(ts="not-a-timestamp")], expected_investigation_id="INV_TEST_01")
    assert res_ts.all_valid is False

    # Provenance verification: valid vs invalid metadata vs unverifiable source
    p_ok = verify_provenance([r_ok], expected_investigation_id="INV_TEST_01")
    assert p_ok.all_verified is True

    p_bad_meta = verify_provenance([_make_record(metric="wrong")], expected_investigation_id="INV_TEST_01")
    assert p_bad_meta.all_verified is False
    assert p_bad_meta.items[0].status == ProvenanceStatus.INVALID_PROVENANCE

    p_bad_src = verify_provenance([_make_record(source_id="ftp://rogue/host")], expected_investigation_id="INV_TEST_01")
    assert p_bad_src.all_verified is False
    assert p_bad_src.items[0].status == ProvenanceStatus.UNVERIFIABLE_SOURCE


def test_canonical_serialization_and_hash_commitments() -> None:
    r1 = _make_record(ts="2026-12-21T15:30:00+05:30")
    r2 = _make_record(ts="2026-12-21T10:00:00Z")
    assert canonicalize_evidence(r1) == canonicalize_evidence(r2)
    assert hash_evidence(r1) == hash_evidence(r2)

    with pytest.raises(ValueError, match="Non-finite float"):
        canonicalize_evidence(_make_record(value=float("nan")))

    r_a = _make_record(eid="EVD_0001")
    r_b = _make_record(
        eid="EVD_0002",
        qid="Q_CONSUMER_LAT",
        service="consumer",
        source_id="http://127.0.0.1:8003/metrics",
        feat="consumer_latency_p99_ms__max",
        overlap="consumer_lat",
    )
    manifest = build_manifest(investigation_id="INV_TEST_01", records=[r_a, r_b])
    assert verify_integrity(records=[r_a, r_b], manifest=manifest).valid is True

    # Tamper value
    t_val = verify_integrity(records=[_make_record(eid="EVD_0001", value=999.0), r_b], manifest=manifest)
    assert t_val.valid is False and any(f.reason_code == "EVIDENCE_CONTENT_TAMPERED" for f in t_val.findings)

    # Tamper timestamp
    t_ts = verify_integrity(records=[_make_record(eid="EVD_0001", ts="2026-12-21T10:00:05Z"), r_b], manifest=manifest)
    assert t_ts.valid is False

    # Tamper source metadata
    t_src = verify_integrity(records=[_make_record(eid="EVD_0001", source_id="http://evil/x"), r_b], manifest=manifest)
    assert t_src.valid is False

    # Missing commitment
    t_miss = verify_integrity(records=[r_a, r_b, _make_record(eid="EVD_0003")], manifest=manifest)
    assert t_miss.valid is False and any(f.reason_code == "MISSING_COMMITMENT" for f in t_miss.findings)

    # Reordered commitments
    reordered = manifest.model_copy(update={"commitments": [manifest.commitments[1], manifest.commitments[0]]})
    t_reord = verify_integrity(records=[r_a, r_b], manifest=reordered)
    assert t_reord.valid is False and any(f.reason_code == "REORDERED_COMMITMENT" for f in t_reord.findings)

    # Hash-chain tampering
    bad_chain = manifest.model_copy(deep=True)
    bad_chain.commitments[1].previous_commitment_hash = "f" * 64
    t_chain = verify_integrity(records=[r_a, r_b], manifest=bad_chain)
    assert t_chain.valid is False and any(f.reason_code == "BROKEN_HASH_CHAIN" for f in t_chain.findings)


def test_necessity_classes_and_correlated_evidence() -> None:
    cfg = VerificationConfig()
    model = TwinFingerprintModel.load(cfg.model_path)
    bayes = BayesianDiagnosisEngine(model)
    eval_recs = load_dataset_split(Path("data/twin/datasets_expanded/evaluation.json"))
    fe = FeatureExtractor(feature_version=model.feature_version, sample_interval_sec=0.3)

    rec = next(r for r in eval_recs if r.hypothesis_id == "PAIR::processor_slowdown+schema_corruption")
    full_fv = fe.extract(rec.samples, normal_medians=model.normal_medians)
    partial_fv = make_partial_initial_fv(full_fv)
    # Integrate processor_latency_p99_ms__max into partial_fv so it is genuinely load-bearing
    p_vals = dict(partial_fv.values)
    p_vals["processor_latency_p99_ms__max"] = full_fv.values["processor_latency_p99_ms__max"]
    test_fv = partial_fv.model_copy(update={"values": p_vals, "coverage": 0.4})

    r_proc = _make_record(eid="EVD_PROC", value=test_fv.values["processor_latency_p99_ms__max"])
    r_dup = _make_record(eid="EVD_DUP", integrated=False, overlap="other_grp")
    nec = analyze_necessity(records=[r_proc, r_dup], full_fv=test_fv, bayesian_engine=bayes, config=cfg)
    by_id = {it.evidence_id: it for it in nec.items}
    assert by_id["EVD_PROC"].classification in (NecessityClass.NECESSARY, NecessityClass.CONTRIBUTING)
    assert by_id["EVD_DUP"].classification == NecessityClass.REDUNDANT

    # Correlated overlap_group (two integrated records in same overlap_group -> INCONCLUSIVE)
    r_db = _make_record(
        eid="EVD_DB",
        qid="Q_PROCESSOR_DB_RO",
        service="processor_db",
        source_id="sqlite_ro://processor_db",
        metric="db_processing_latency_avg_ms",
        overlap="processor_lat",
        integrated=True,
    )
    nec_corr = analyze_necessity(records=[r_proc, r_db], full_fv=test_fv, bayesian_engine=bayes, config=cfg)
    assert all(it.classification == NecessityClass.INCONCLUSIVE for it in nec_corr.items)


def test_evidence_gate_valid_hash_never_overrides_unsupported_diagnosis() -> None:
    cfg = VerificationConfig()
    model = TwinFingerprintModel.load(cfg.model_path)
    cal = load_calibration_artifact(cfg.calibration_path)
    gate = VerifiedDiagnosisGate(model=model, calibration=cal, model_path=cfg.model_path)
    eval_recs = load_dataset_split(Path("data/twin/datasets_expanded/evaluation.json"))
    fe = FeatureExtractor(feature_version=model.feature_version, sample_interval_sec=0.3)

    full_fv = fe.extract(eval_recs[0].samples, normal_medians=model.normal_medians)
    diag = gate.diagnose_feature_vector(full_fv)

    # Even with valid SHA-256 hash & provenance, an ACCEPTED diagnosis with zero necessary/contributing records -> DIAGNOSIS_NOT_SUPPORTED
    fake_accepted = diag.model_copy(
        update={
            "decision_status": DecisionStatus.ACCEPTED_KNOWN_DIAGNOSIS,
            "accepted_hypothesis": "processor_slowdown",
        }
    )
    rec_redundant = _make_record(eid="EVD_REDUNDANT", inv_id="INV_GATE_01", integrated=False)
    ctrl = VerificationController(model=model, registry=None, config=cfg)
    rep = ctrl.verify(
        EvidenceVerificationRequest(
            investigation_id="INV_GATE_01",
            evidence_records=[rec_redundant],
            feature_vector=full_fv,
            diagnosis_response=fake_accepted,
        ),
        persist=False,
    )
    assert rep.integrity_validation.valid is True
    assert rep.gate_decision == EvidenceGateDecision.DIAGNOSIS_NOT_SUPPORTED
    # Deterministic repeatability check
    rep2 = ctrl.verify(
        EvidenceVerificationRequest(
            investigation_id="INV_GATE_01",
            evidence_records=[rec_redundant],
            feature_vector=full_fv,
            diagnosis_response=fake_accepted,
            manifest=rep.manifest,
        ),
        persist=False,
    )
    assert rep.gate_decision == rep2.gate_decision
    assert rep.manifest.manifest_hash == rep2.manifest.manifest_hash


def test_registry_persistence_api_and_isolation(tmp_path: Path) -> None:
    db_path = tmp_path / "evd_reg.db"
    app = create_app(registry_db_path=db_path)
    client = TestClient(app)

    assert client.get("/evidence/health").status_code == 200
    assert client.get("/evidence/model-info").status_code == 200

    rec = _make_record(inv_id="INV_API_01")
    c_resp = client.post(
        "/evidence/commit",
        json={"investigation_id": "INV_API_01", "evidence_records": [rec.model_dump()]},
    )
    assert c_resp.status_code == 200
    manifest = c_resp.json()

    # Immutable duplicate commitment rejected with 409
    c_dup = client.post(
        "/evidence/commit",
        json={"investigation_id": "INV_API_01", "evidence_records": [rec.model_dump()]},
    )
    assert c_dup.status_code == 409

    assert client.get("/evidence/manifest/INV_API_01").status_code == 200
    vc = client.post(
        "/evidence/verify-commitment",
        json={"evidence_records": [rec.model_dump()], "manifest": manifest},
    )
    assert vc.status_code == 200 and vc.json()["valid"] is True

    # Verify full /evidence/verify + /evidence/status
    cfg = VerificationConfig()
    model = TwinFingerprintModel.load(cfg.model_path)
    cal = load_calibration_artifact(cfg.calibration_path)
    gate = VerifiedDiagnosisGate(model=model, calibration=cal, model_path=cfg.model_path)
    eval_recs = load_dataset_split(Path("data/twin/datasets_expanded/evaluation.json"))
    fe = FeatureExtractor(feature_version=model.feature_version, sample_interval_sec=0.3)
    full_fv = fe.extract(eval_recs[0].samples, normal_medians=model.normal_medians)
    diag = gate.diagnose_feature_vector(full_fv)

    v_resp = client.post(
        "/evidence/verify",
        json={
            "investigation_id": "INV_API_01",
            "evidence_records": [rec.model_dump()],
            "feature_vector": full_fv.model_dump(),
            "diagnosis_response": diag.model_dump(mode="json"),
            "manifest": manifest,
        },
    )
    assert v_resp.status_code == 200
    assert client.get("/evidence/status").json()["recent_verifications"][0]["investigation_id"] == "INV_API_01"

    # Ground-truth isolation across all Phase 7 modules
    for mod in (
        canonical_serializer,
        config,
        evidence_gate,
        evidence_id_validator,
        evidence_registry,
        hash_commitment,
        inference_service,
        integrity_verifier,
        necessity_analyzer,
        provenance_verifier,
        verification_controller,
    ):
        src = inspect.getsource(mod)
        assert "ground_truth" not in src
        assert "fault_injector" not in src
        assert "_control/fault" not in src
