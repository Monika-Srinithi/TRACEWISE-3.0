"""Unit, API, and isolation tests for Phase 4 Bayesian Differential Diagnosis Engine."""

from __future__ import annotations

import inspect
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tracewise.diagnosis import bayesian_engine, inference_service, likelihood, posterior, priors
from tracewise.diagnosis.bayesian_engine import BayesianDiagnosisEngine
from tracewise.diagnosis.config import DiagnosisConfig
from tracewise.diagnosis.evaluation import evaluate_bayesian_engine
from tracewise.diagnosis.inference_service import create_app
from tracewise.diagnosis.posterior import compute_posterior
from tracewise.diagnosis.priors import build_priors, validate_priors
from tracewise.twin.config import ALL_HYPOTHESES
from tracewise.twin.dataset_builder import load_dataset_split
from tracewise.twin.fingerprint_model import TwinFingerprintModel
from tracewise.twin.schemas import TelemetrySample


def _load_v2_model() -> TwinFingerprintModel:
    return TwinFingerprintModel.load(Path("artifacts/twin_v2/twin_fingerprint_model_v2.json"))


def test_prior_validation() -> None:
    u = build_priors("uniform")
    assert len(u) == 16
    assert sum(u.values()) == pytest.approx(1.0)

    op = build_priors("operational")
    assert sum(op.values()) == pytest.approx(1.0)
    assert op["NORMAL"] > op["producer_slowdown"] > op["PAIR::broker_backlog+producer_slowdown"]

    with pytest.raises(ValueError, match="sum to 1.0"):
        validate_priors({h: 0.1 for h in ALL_HYPOTHESES})

    bad = dict(u)
    bad["NORMAL"] = -0.1
    with pytest.raises(ValueError, match="Invalid prior"):
        validate_priors(bad)

    with pytest.raises(ValueError, match="Missing="):
        validate_priors({"NORMAL": 1.0})


def test_posterior_numerical_stability_and_zero_priors() -> None:
    lls = {h: -10000.0 - i * 2.0 for i, h in enumerate(ALL_HYPOTHESES)}
    p = build_priors("uniform")
    post, ent, margin = compute_posterior(lls, p)
    assert sum(post.values()) == pytest.approx(1.0, abs=1e-6)
    assert all(0.0 <= v <= 1.0 for v in post.values())
    assert post["NORMAL"] > post[ALL_HYPOTHESES[1]]
    assert ent >= 0.0 and margin >= 0.0

    # Zero prior must yield zero posterior
    custom = {h: (0.0 if h == "NORMAL" else 1.0 / 15.0) for h in ALL_HYPOTHESES}
    post2, _, _ = compute_posterior(lls, custom)
    assert post2["NORMAL"] == 0.0
    assert sum(post2.values()) == pytest.approx(1.0, abs=1e-6)


def test_insufficient_and_missing_telemetry() -> None:
    model = _load_v2_model()
    engine = BayesianDiagnosisEngine(model)

    empty_resp = engine.diagnose_samples([])
    assert empty_resp.status == "INSUFFICIENT_EVIDENCE"

    low_cov = [
        TelemetrySample(observation_timestamp="2026-12-21T10:00:00Z"),
        TelemetrySample(observation_timestamp="2026-12-21T10:00:01Z"),
    ]
    low_resp = engine.diagnose_samples(low_cov)
    assert low_resp.status == "INSUFFICIENT_EVIDENCE"


def test_deterministic_16_hypotheses_and_temporal_windows() -> None:
    model = _load_v2_model()
    eval_recs = load_dataset_split(Path("data/twin/datasets_expanded/evaluation.json"))
    sample_rec = next(r for r in eval_recs if r.hypothesis_id == "processor_slowdown")

    eng_cov = BayesianDiagnosisEngine(model, likelihood_mode="covariance_gaussian")
    eng_marg = BayesianDiagnosisEngine(model, likelihood_mode="marginal_independent")

    r1 = eng_cov.diagnose_samples(sample_rec.samples)
    r2 = eng_cov.diagnose_samples(sample_rec.samples)
    assert r1.model_dump() == r2.model_dump()
    assert r1.status == "OK"
    assert len(r1.posteriors) == 16
    assert r1.leading_hypothesis == "processor_slowdown"
    assert len(r1.explanations) == 3

    # Temporal multi-window (6 samples -> 2 non-overlapping windows of size 3)
    multi = sample_rec.samples + sample_rec.samples
    r_multi = eng_cov.diagnose_samples(multi, window_size=3)
    assert r_multi.window_count == 2
    assert r_multi.leading_hypothesis == "processor_slowdown"

    # Covariance vs marginal likelihoods differ due to off-diagonal covariance
    r_marg = eng_marg.diagnose_samples(sample_rec.samples)
    assert r_marg.posteriors[0].log_likelihood != r1.posteriors[0].log_likelihood


def test_diagnosis_api_and_ground_truth_isolation() -> None:
    app = create_app()
    client = TestClient(app)

    assert client.get("/health").status_code == 200
    info = client.get("/diagnose/model-info").json()
    assert len(info["hypotheses"]) == 16

    eval_recs = load_dataset_split(Path("data/twin/datasets_expanded/evaluation.json"))
    payload = {
        "samples": [s.model_dump() for s in eval_recs[0].samples],
        "prior_scheme": "uniform",
    }
    resp = client.post("/diagnose", json=payload)
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["posteriors"]) == 16
    assert sum(p["posterior_probability"] for p in data["posteriors"]) == pytest.approx(1.0, abs=1e-4)

    batch_resp = client.post("/diagnose/batch", json=[payload, payload])
    assert batch_resp.status_code == 200
    assert len(batch_resp.json()) == 2

    # Isolation check: no diagnosis module imports fault_injector or references ground_truth.db
    for mod in (bayesian_engine, inference_service, likelihood, posterior, priors):
        src = inspect.getsource(mod)
        assert "ground_truth" not in src
        assert "fault_injector" not in src
        assert "_control/fault" not in src


def test_evaluation_rejects_non_eval_split() -> None:
    model = _load_v2_model()
    eng = BayesianDiagnosisEngine(model)
    train_recs = load_dataset_split(Path("data/twin/datasets_expanded/train.json"))
    with pytest.raises(ValueError, match="non-evaluation"):
        evaluate_bayesian_engine(eng, train_recs)
