"""Held-out evaluation of TwinFingerprintModel (uses evaluation split ONLY)."""

from __future__ import annotations

import random
from collections import defaultdict
from typing import Any, Dict, List

import numpy as np

from tracewise.twin.fingerprint_model import TwinFingerprintModel
from tracewise.twin.inference import FingerprintInferenceEngine
from tracewise.twin.schemas import ExperimentTelemetryRecord, TelemetrySample


def _mask_samples(samples: List[TelemetrySample], missing_rate: float, rng: random.Random) -> List[TelemetrySample]:
    if missing_rate <= 0.0:
        return samples
    signal_fields = [
        "producer_throughput_rps",
        "broker_pending_count",
        "consumer_latency_p99_ms",
        "consumer_throughput_rps",
        "validator_error_rate",
        "processor_latency_p99_ms",
        "processor_throughput_rps",
    ]
    masked: List[TelemetrySample] = []
    for s in samples:
        d = s.model_dump()
        for f in signal_fields:
            if rng.random() < missing_rate:
                d[f] = None
        masked.append(TelemetrySample.model_validate(d))
    return masked


def evaluate_fingerprint_model(
    model: TwinFingerprintModel,
    eval_records: List[ExperimentTelemetryRecord],
    *,
    sample_interval_sec: float = 0.4,
) -> Dict[str, Any]:
    """Evaluate learned fingerprints on held-out evaluation records."""
    for rec in eval_records:
        if rec.split != "evaluation":
            raise ValueError(f"Evaluation received non-evaluation record {rec.experiment_id} (split={rec.split!r})")

    engine = FingerprintInferenceEngine(model, sample_interval_sec=sample_interval_sec)

    per_hyp_scores: Dict[str, List[float]] = defaultdict(list)
    per_hyp_maha: Dict[str, List[float]] = defaultdict(list)
    per_hyp_top1_match: Dict[str, List[int]] = defaultdict(list)
    confusion: Dict[str, Dict[str, int]] = defaultdict(lambda: defaultdict(int))

    normal_fit_on_normal: List[float] = []
    normal_fit_on_fault: List[float] = []
    single_vs_pair_correct: List[int] = []

    for rec in eval_records:
        res = engine.infer(rec.samples)
        all_scores = {"NORMAL": res.normal_fit}
        all_scores.update(res.hypothesis_fits)

        best_hyp = max(all_scores.items(), key=lambda kv: kv[1].log_likelihood)[0]
        confusion[rec.hypothesis_id][best_hyp] += 1

        true_score = all_scores.get(rec.hypothesis_id)
        if true_score is not None:
            per_hyp_scores[rec.hypothesis_id].append(true_score.normalized_fit_score)
            per_hyp_maha[rec.hypothesis_id].append(true_score.mahalanobis_distance)
            per_hyp_top1_match[rec.hypothesis_id].append(1 if best_hyp == rec.hypothesis_id else 0)

        if rec.mode == "NORMAL":
            normal_fit_on_normal.append(res.normal_fit.normalized_fit_score)
        else:
            normal_fit_on_fault.append(res.normal_fit.normalized_fit_score)
            best_fault = max(res.hypothesis_fits.items(), key=lambda kv: kv[1].log_likelihood)[1]
            single_vs_pair_correct.append(1 if best_fault.mode == rec.mode else 0)

    per_hypothesis_report: Dict[str, Any] = {}
    for hyp_id in sorted(per_hyp_scores.keys()):
        scores = per_hyp_scores[hyp_id]
        mahas = per_hyp_maha[hyp_id]
        matches = per_hyp_top1_match[hyp_id]
        per_hypothesis_report[hyp_id] = {
            "eval_count": len(scores),
            "mean_fit_score": round(float(np.mean(scores)), 4),
            "std_fit_score": round(float(np.std(scores)), 4),
            "mean_mahalanobis": round(float(np.mean(mahas)), 4),
            "nearest_fingerprint_match_rate": round(float(np.mean(matches)), 4),
        }

    # Sensitivity to missing telemetry (10% and 25% dropped signals)
    missing_sensitivity: Dict[str, Any] = {}
    rng = random.Random(9999)
    for drop_rate in (0.10, 0.25):
        coverages: List[float] = []
        matches: List[int] = []
        for rec in eval_records:
            masked = _mask_samples(rec.samples, drop_rate, rng)
            res = engine.infer(masked)
            coverages.append(res.observation_coverage)
            all_scores = {"NORMAL": res.normal_fit, **res.hypothesis_fits}
            best_hyp = max(all_scores.items(), key=lambda kv: kv[1].log_likelihood)[0]
            matches.append(1 if best_hyp == rec.hypothesis_id else 0)
        missing_sensitivity[f"drop_{int(drop_rate * 100)}pct"] = {
            "mean_coverage": round(float(np.mean(coverages)), 4),
            "nearest_fingerprint_match_rate": round(float(np.mean(matches)), 4),
        }

    overall_match = [m for ms in per_hyp_top1_match.values() for m in ms]
    return {
        "model_version": model.model_version,
        "feature_version": model.feature_version,
        "eval_record_count": len(eval_records),
        "overall_nearest_fingerprint_match_rate": round(float(np.mean(overall_match)) if overall_match else 0.0, 4),
        "normal_vs_fault_separation": {
            "mean_normal_fit_on_normal": round(float(np.mean(normal_fit_on_normal)) if normal_fit_on_normal else 0.0, 4),
            "mean_normal_fit_on_fault": round(float(np.mean(normal_fit_on_fault)) if normal_fit_on_fault else 0.0, 4),
        },
        "single_vs_pair_mode_separability": round(
            float(np.mean(single_vs_pair_correct)) if single_vs_pair_correct else 0.0, 4
        ),
        "per_hypothesis": per_hypothesis_report,
        "pair_non_additivity": model.pair_non_additivity,
        "missing_telemetry_sensitivity": missing_sensitivity,
        "confusion_matrix": {k: dict(v) for k, v in sorted(confusion.items())},
    }
