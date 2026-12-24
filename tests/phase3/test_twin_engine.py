"""Unit and integration tests for Phase 3 Learned Twin Fingerprint Engine."""

from __future__ import annotations

from pathlib import Path

import pytest

from tracewise.twin.config import ALL_HYPOTHESES, TwinConfig
from tracewise.twin.dataset_builder import (
    DatasetLeakageError,
    load_dataset_split,
    validate_split_isolation,
)
from tracewise.twin.evaluation import evaluate_fingerprint_model
from tracewise.twin.feature_extractor import FeatureExtractor
from tracewise.twin.fingerprint_model import TwinFingerprintModel
from tracewise.twin.inference import FingerprintInferenceEngine
from tracewise.twin.schemas import TelemetrySample
from tracewise.twin.training import train_fingerprint_model


def test_feature_extractor_preserves_missingness() -> None:
    samples = [
        TelemetrySample(
            observation_timestamp="2026-12-21T10:00:00Z",
            producer_generated_count=10.0,
            broker_pending_count=0.0,
            consumer_latency_p99_ms=None,
            processor_latency_p99_ms=25.0,
        ),
        TelemetrySample(
            observation_timestamp="2026-12-21T10:00:01Z",
            producer_generated_count=14.0,
            broker_pending_count=2.0,
            consumer_latency_p99_ms=None,
            processor_latency_p99_ms=35.0,
        ),
    ]
    fe = FeatureExtractor(sample_interval_sec=1.0)
    fv = fe.extract(samples)
    assert fv.values["producer_gen_rate"] == pytest.approx(4.0)
    assert fv.values["broker_pending_count__slope"] == pytest.approx(2.0)
    assert fv.values["consumer_latency_p99_ms__max"] is None
    assert "consumer_latency_p99_ms__max" in fv.missing_features
    assert 0.0 < fv.coverage < 1.0


def test_saved_dataset_splits_are_strictly_isolated() -> None:
    ds_dir = Path("data/twin/datasets")
    train_recs = load_dataset_split(ds_dir / "train.json")
    cal_recs = load_dataset_split(ds_dir / "calibration.json")
    eval_recs = load_dataset_split(ds_dir / "evaluation.json")

    report = validate_split_isolation(train_recs, cal_recs, eval_recs)
    assert report["leakage_free"] is True
    assert set(report["hypotheses_covered"]["train"]) == set(ALL_HYPOTHESES)
    assert set(report["hypotheses_covered"]["calibration"]) == set(ALL_HYPOTHESES)
    assert set(report["hypotheses_covered"]["evaluation"]) == set(ALL_HYPOTHESES)

    # Leakage detection: duplicating a train record into evaluation must fail
    leaked = eval_recs + [train_recs[0].model_copy(update={"split": "evaluation"})]
    with pytest.raises(DatasetLeakageError):
        validate_split_isolation(train_recs, cal_recs, leaked)


def test_training_reproducibility_serialization_and_inference(tmp_path: Path) -> None:
    ds_dir = Path("data/twin/datasets")
    train_recs = load_dataset_split(ds_dir / "train.json")
    eval_recs = load_dataset_split(ds_dir / "evaluation.json")

    m1 = train_fingerprint_model(train_recs)
    m2 = train_fingerprint_model(train_recs)
    assert m1.normal_medians == m2.normal_medians
    assert set(m1.fingerprints.keys()) == set(ALL_HYPOTHESES)
    assert len(m1.pair_non_additivity) == 10

    # Serialization & independent reload
    model_path = m1.save(tmp_path / "model.json")
    loaded = TwinFingerprintModel.load(model_path)
    assert loaded.model_version == m1.model_version
    assert loaded.fingerprints["NORMAL"].mean == m1.fingerprints["NORMAL"].mean

    # Training must reject non-train records
    with pytest.raises(ValueError, match="non-train"):
        train_fingerprint_model(eval_recs)

    # Inference interface returns fits without making root-cause decision
    engine = FingerprintInferenceEngine(loaded)
    res = engine.infer(eval_recs[0].samples)
    assert res.model_version == loaded.model_version
    assert len(res.hypothesis_fits) == 15
    assert res.normal_fit.hypothesis_id == "NORMAL"
    assert len(res.normal_fit.strongest_matching_features) > 0


def test_evaluation_rejects_non_eval_and_reports_metrics() -> None:
    ds_dir = Path("data/twin/datasets")
    train_recs = load_dataset_split(ds_dir / "train.json")
    eval_recs = load_dataset_split(ds_dir / "evaluation.json")
    model = TwinFingerprintModel.load(Path("artifacts/twin/twin_fingerprint_model.json"))

    with pytest.raises(ValueError, match="non-evaluation"):
        evaluate_fingerprint_model(model, train_recs)

    report = evaluate_fingerprint_model(model, eval_recs)
    assert report["eval_record_count"] == len(eval_recs)
    assert report["normal_vs_fault_separation"]["mean_normal_fit_on_normal"] > report["normal_vs_fault_separation"]["mean_normal_fit_on_fault"]
    assert "drop_10pct" in report["missing_telemetry_sensitivity"]
    assert "drop_25pct" in report["missing_telemetry_sensitivity"]
