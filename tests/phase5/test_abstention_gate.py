"""Comprehensive unit, policy, isolation, and API tests for Phase 5 Abstention Gate."""

from __future__ import annotations

import inspect
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tracewise.abstention import (
    abstention_gate,
    calibration,
    conformal_engine,
    decision_policy,
    inference_service,
    nonconformity,
    prediction_set,
    unknown_detector,
)
from tracewise.abstention.abstention_gate import (
    ModelCalibrationMismatchError,
    VerifiedDiagnosisGate,
)
from tracewise.abstention.calibration import (
    build_calibration_artifact,
    compute_file_sha256,
    load_calibration_artifact,
)
from tracewise.abstention.conformal_engine import compute_conformal_p_value
from tracewise.abstention.decision_policy import evaluate_decision_policy
from tracewise.abstention.inference_service import create_app
from tracewise.abstention.nonconformity import NonconformityScorer
from tracewise.abstention.prediction_set import build_prediction_set, validate_significance_level
from tracewise.abstention.schemas import DecisionStatus
from tracewise.abstention.unknown_detector import assess_unknown_risk
from tracewise.twin.config import ALL_HYPOTHESES
from tracewise.twin.dataset_builder import load_dataset_split
from tracewise.twin.feature_extractor import FeatureExtractor
from tracewise.twin.fingerprint_model import TwinFingerprintModel
from tracewise.twin.schemas import TelemetrySample


def _load_gate() -> tuple[VerifiedDiagnosisGate, TwinFingerprintModel]:
    mpath = Path("artifacts/twin_v2/twin_fingerprint_model_v2.json")
    cpath = Path("artifacts/abstention/conformal_calibration.json")
    model = TwinFingerprintModel.load(mpath)
    cal = load_calibration_artifact(cpath)
    return VerifiedDiagnosisGate(model=model, calibration=cal, model_path=mpath), model


def test_nonconformity_scores_and_finite_sample_pvalues() -> None:
    model = TwinFingerprintModel.load(Path("artifacts/twin_v2/twin_fingerprint_model_v2.json"))
    eval_recs = load_dataset_split(Path("data/twin/datasets_expanded/evaluation.json"))
    fe = FeatureExtractor(feature_version=model.feature_version, sample_interval_sec=0.3)
    fv = fe.extract(eval_recs[0].samples, normal_medians=model.normal_medians)

    s_maha = NonconformityScorer(model, method="mahalanobis_norm").score_feature_vector(fv)
    s_nll = NonconformityScorer(model, method="neg_log_likelihood_per_dim").score_feature_vector(fv)
    assert len(s_maha) == 16 and len(s_nll) == 16
    assert all(v >= 0.0 for v in s_maha.values())

    # Finite-sample p-value & tie handling
    cal_scores = [1.0, 2.0, 2.0, 4.0]
    assert compute_conformal_p_value(2.0, cal_scores, tie_mode="conservative") == pytest.approx(4.0 / 5.0)
    assert compute_conformal_p_value(2.0, cal_scores, tie_mode="midpoint") == pytest.approx(3.0 / 5.0)
    assert compute_conformal_p_value(5.0, cal_scores, tie_mode="conservative") == pytest.approx(1.0 / 5.0)


def test_prediction_sets_and_significance_validation() -> None:
    with pytest.raises(ValueError, match="Significance level"):
        validate_significance_level(0.0)
    with pytest.raises(ValueError, match="Significance level"):
        validate_significance_level(1.0)

    pvals = {"A": 0.02, "B": 0.04}
    assert build_prediction_set(pvals, 0.05) == ([], "EMPTY")
    assert build_prediction_set({"A": 0.20, "B": 0.03}, 0.05) == (["A"], "SINGLETON")
    assert build_prediction_set({"A": 0.30, "B": 0.20}, 0.05) == (["A", "B"], "MULTIPLE")


def test_decision_policy_high_posterior_failed_conformal_and_low_posterior() -> None:
    # 15. High Bayesian posterior with failed conformal compatibility -> MUST abstain as UNKNOWN
    assess_unk = assess_unknown_risk(
        prediction_set=[], p_values={"A": 0.01}, observation_coverage=1.0, sample_count=3, min_coverage=0.30
    )
    dec_unk = evaluate_decision_policy(
        assessment=assess_unk,
        prediction_set=[],
        p_values={"A": 0.01},
        leading_bayesian_hypothesis="processor_slowdown",
        leading_bayesian_posterior=0.9999,
        posterior_accept_threshold=0.80,
    )
    assert dec_unk.status == DecisionStatus.UNKNOWN_OR_OUT_OF_MODEL
    assert dec_unk.accepted_hypothesis is None

    # 16. Low Bayesian posterior with singleton conformal compatibility -> MUST abstain as AMBIGUOUS
    assess_ok = assess_unknown_risk(
        prediction_set=["processor_slowdown"],
        p_values={"processor_slowdown": 0.50},
        observation_coverage=1.0,
        sample_count=3,
        min_coverage=0.30,
    )
    dec_low = evaluate_decision_policy(
        assessment=assess_ok,
        prediction_set=["processor_slowdown"],
        p_values={"processor_slowdown": 0.50},
        leading_bayesian_hypothesis="processor_slowdown",
        leading_bayesian_posterior=0.45,
        posterior_accept_threshold=0.80,
    )
    assert dec_low.status == DecisionStatus.AMBIGUOUS_DIAGNOSIS
    assert dec_low.accepted_hypothesis is None

    # NORMAL singleton acceptance -> NORMAL_OPERATION
    dec_norm = evaluate_decision_policy(
        assessment=assess_ok,
        prediction_set=["NORMAL"],
        p_values={"NORMAL": 0.60},
        leading_bayesian_hypothesis="NORMAL",
        leading_bayesian_posterior=0.92,
        posterior_accept_threshold=0.80,
    )
    assert dec_norm.status == DecisionStatus.NORMAL_OPERATION


def test_calibration_manifest_leakage_and_version_mismatch(tmp_path: Path) -> None:
    mpath = Path("artifacts/twin_v2/twin_fingerprint_model_v2.json")
    cpath = Path("artifacts/abstention/conformal_calibration.json")
    model = TwinFingerprintModel.load(mpath)
    cal = load_calibration_artifact(cpath)

    assert cal.manifest.model_sha256 == compute_file_sha256(mpath)
    assert cal.manifest.total_calibration_runs == 320
    assert set(cal.manifest.runs_per_hypothesis.keys()) == set(ALL_HYPOTHESES)
    assert all(v == 20 for v in cal.manifest.runs_per_hypothesis.values())

    # Zero ID/seed overlap between conformal calibration cohort and Phase 3 train/eval splits
    ccal_recs = load_dataset_split(Path("data/abstention/conformal_calibration_cohort.json"))
    train_recs = load_dataset_split(Path("data/twin/datasets_expanded/train.json"))
    eval_recs = load_dataset_split(Path("data/twin/datasets_expanded/evaluation.json"))
    ccal_ids = {r.experiment_id for r in ccal_recs}
    ccal_seeds = {r.seed for r in ccal_recs}
    other_ids = {r.experiment_id for r in (train_recs + eval_recs)}
    other_seeds = {r.seed for r in (train_recs + eval_recs)}
    assert len(ccal_ids.intersection(other_ids)) == 0
    assert len(ccal_seeds.intersection(other_seeds)) == 0

    # Model version mismatch must fail loudly
    bad_model = model.model_copy(update={"model_version": "wrong-version"})
    with pytest.raises(ModelCalibrationMismatchError):
        VerifiedDiagnosisGate(model=bad_model, calibration=cal)

    # Duplicate ID in calibration builder rejected
    with pytest.raises(ValueError, match="Duplicate experiment_id"):
        build_calibration_artifact(
            model=model,
            model_path=mpath,
            cal_records=[ccal_recs[0], ccal_recs[0]],
            dataset_path=Path("dummy.json"),
        )


def test_known_unknown_missing_insufficient_and_repeatability() -> None:
    gate, _ = _load_gate()
    eval_recs = load_dataset_split(Path("data/twin/datasets_expanded/evaluation.json"))
    unk_recs = load_dataset_split(Path("data/abstention/unknown_fault_cohort.json"))

    # Insufficient evidence
    ins = gate.diagnose_samples([])
    assert ins.decision_status == DecisionStatus.INSUFFICIENT_EVIDENCE

    # Known NORMAL, SINGLE, PAIR include true class in prediction set & deterministic repeatability
    for hyp_target in ("NORMAL", "producer_slowdown", "PAIR::broker_backlog+producer_slowdown"):
        rec = next(r for r in eval_recs if r.hypothesis_id == hyp_target)
        r1 = gate.diagnose_samples(rec.samples, significance_level=0.05)
        r2 = gate.diagnose_samples(rec.samples, significance_level=0.05)
        assert r1.model_dump() == r2.model_dump()
        assert hyp_target in r1.prediction_set

    # Unknown out-of-model fault triggers UNKNOWN_OR_OUT_OF_MODEL
    ext_unk = next(r for r in unk_recs if r.hypothesis_id == "UNKNOWN::extreme_processor_regime")
    u_resp = gate.diagnose_samples(ext_unk.samples, significance_level=0.05)
    assert u_resp.decision_status == DecisionStatus.UNKNOWN_OR_OUT_OF_MODEL
    assert u_resp.accepted_hypothesis is None

    # Missing telemetry still executes cleanly
    partial = [
        TelemetrySample(
            observation_timestamp=s.observation_timestamp,
            producer_generated_count=s.producer_generated_count,
            processor_latency_p99_ms=s.processor_latency_p99_ms,
        )
        for s in eval_recs[0].samples
    ]
    p_resp = gate.diagnose_samples(partial)
    assert p_resp.observation_coverage < 1.0


def test_api_endpoints_and_ground_truth_isolation() -> None:
    app = create_app()
    client = TestClient(app)
    assert client.get("/health").status_code == 200
    assert client.get("/abstention/model-info").status_code == 200
    cal_info = client.get("/abstention/calibration-info").json()
    assert cal_info["total_calibration_runs"] == 320

    eval_recs = load_dataset_split(Path("data/twin/datasets_expanded/evaluation.json"))
    payload = {"samples": [s.model_dump() for s in eval_recs[0].samples]}
    r = client.post("/diagnose/verified", json=payload)
    assert r.status_code == 200
    assert len(r.json()["conformal_scores"]) == 16

    rb = client.post("/diagnose/verified/batch", json=[payload])
    assert rb.status_code == 200 and len(rb.json()) == 1

    # Ground-truth isolation across all abstention modules
    for mod in (
        abstention_gate,
        calibration,
        conformal_engine,
        decision_policy,
        inference_service,
        nonconformity,
        prediction_set,
        unknown_detector,
    ):
        src = inspect.getsource(mod)
        assert "ground_truth" not in src
        assert "fault_injector" not in src
        assert "_control/fault" not in src
