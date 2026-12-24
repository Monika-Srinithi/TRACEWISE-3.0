"""Held-out evaluation and ablation protocol for the Phase 4 Bayesian Diagnosis Engine."""

from __future__ import annotations

import math
import random
from collections import defaultdict
from typing import Any, Dict, List, Tuple

import numpy as np

from tracewise.diagnosis.bayesian_engine import BayesianDiagnosisEngine
from tracewise.diagnosis.config import DiagnosisConfig
from tracewise.twin.config import ALL_HYPOTHESES
from tracewise.twin.evaluation import _mask_samples
from tracewise.twin.fingerprint_model import TwinFingerprintModel
from tracewise.twin.inference import FingerprintInferenceEngine
from tracewise.twin.schemas import ExperimentTelemetryRecord


def _wilson_ci(successes: int, total: int, z: float = 1.96) -> Tuple[float, float]:
    if total == 0:
        return (0.0, 0.0)
    p = successes / total
    denom = 1.0 + z * z / total
    center = (p + z * z / (2.0 * total)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + z * z / (4.0 * total)) / total)) / denom
    return (round(max(0.0, center - half), 4), round(min(1.0, center + half), 4))


def evaluate_bayesian_engine(
    engine: BayesianDiagnosisEngine,
    eval_records: List[ExperimentTelemetryRecord],
    *,
    prior_scheme: str = "uniform",
) -> Dict[str, Any]:
    """Evaluate Bayesian diagnosis on untouched evaluation records."""
    for rec in eval_records:
        if rec.split != "evaluation":
            raise ValueError(f"Evaluation received non-evaluation record {rec.experiment_id} (split={rec.split!r})")

    n = len(eval_records)
    top1_hits = 0
    top3_hits = 0
    log_losses: List[float] = []
    brier_scores: List[float] = []
    confidences: List[float] = []
    correctness: List[int] = []

    confusion: Dict[str, Dict[str, int]] = defaultdict(lambda: defaultdict(int))
    tp: Dict[str, int] = defaultdict(int)
    fp: Dict[str, int] = defaultdict(int)
    fn: Dict[str, int] = defaultdict(int)

    normal_correct = 0
    normal_total = 0
    fault_detected = 0
    fault_total = 0
    mode_correct = 0

    for rec in eval_records:
        resp = engine.diagnose_samples(rec.samples, prior_scheme=prior_scheme)
        assert resp.status == "OK" and len(resp.posteriors) == len(ALL_HYPOTHESES)
        p_map = {p.hypothesis_id: p.posterior_probability for p in resp.posteriors}
        ranked_ids = [p.hypothesis_id for p in resp.posteriors]
        pred = ranked_ids[0]
        true_h = rec.hypothesis_id

        confusion[true_h][pred] += 1
        is_hit = 1 if pred == true_h else 0
        top1_hits += is_hit
        if true_h in ranked_ids[:3]:
            top3_hits += 1

        if pred == true_h:
            tp[true_h] += 1
        else:
            fp[pred] += 1
            fn[true_h] += 1

        p_true = max(p_map[true_h], 1e-12)
        log_losses.append(-math.log(p_true))

        brier = sum((p_map[h] - (1.0 if h == true_h else 0.0)) ** 2 for h in ALL_HYPOTHESES)
        brier_scores.append(brier)

        confidences.append(resp.leading_posterior)
        correctness.append(is_hit)

        if rec.mode == "NORMAL":
            normal_total += 1
            if pred == "NORMAL":
                normal_correct += 1
        else:
            fault_total += 1
            if pred != "NORMAL":
                fault_detected += 1
            if resp.posteriors[0].mode == rec.mode:
                mode_correct += 1

    # Expected Calibration Error (10 equal-width bins)
    ece = 0.0
    bins_report: List[Dict[str, Any]] = []
    for b in range(10):
        lo, hi = b * 0.1, (b + 1) * 0.1
        idxs = [
            i for i, c in enumerate(confidences)
            if (lo <= c < hi) or (b == 9 and c == 1.0)
        ]
        if not idxs:
            continue
        avg_conf = float(np.mean([confidences[i] for i in idxs]))
        avg_acc = float(np.mean([correctness[i] for i in idxs]))
        ece += (len(idxs) / n) * abs(avg_acc - avg_conf)
        bins_report.append(
            {
                "bin": f"[{lo:.1f}, {hi:.1f}]",
                "count": len(idxs),
                "mean_confidence": round(avg_conf, 4),
                "empirical_accuracy": round(avg_acc, 4),
            }
        )

    per_hyp: Dict[str, Any] = {}
    for h in ALL_HYPOTHESES:
        t_p, f_p, f_n = tp[h], fp[h], fn[h]
        prec = t_p / (t_p + f_p) if (t_p + f_p) > 0 else 0.0
        rec_v = t_p / (t_p + f_n) if (t_p + f_n) > 0 else 0.0
        f1 = (2 * prec * rec_v / (prec + rec_v)) if (prec + rec_v) > 0 else 0.0
        per_hyp[h] = {
            "precision": round(prec, 4),
            "recall": round(rec_v, 4),
            "f1": round(f1, 4),
            "support": t_p + f_n,
        }

    return {
        "eval_count": n,
        "prior_scheme": prior_scheme,
        "likelihood_mode": engine.likelihood_estimator.likelihood_mode,
        "top1_accuracy": round(top1_hits / n, 4),
        "top1_wilson_95ci": list(_wilson_ci(top1_hits, n)),
        "top3_accuracy": round(top3_hits / n, 4),
        "multiclass_log_loss": round(float(np.mean(log_losses)), 4),
        "brier_score": round(float(np.mean(brier_scores)), 4),
        "expected_calibration_error": round(ece, 4),
        "calibration_bins": bins_report,
        "normal_vs_fault_discrimination": {
            "normal_specificity": round(normal_correct / max(normal_total, 1), 4),
            "fault_sensitivity": round(fault_detected / max(fault_total, 1), 4),
        },
        "single_vs_pair_mode_accuracy": round(mode_correct / max(fault_total, 1), 4),
        "per_hypothesis": per_hyp,
        "confusion_matrix": {k: dict(v) for k, v in sorted(confusion.items())},
    }


def run_ablation_suite(
    model: TwinFingerprintModel,
    eval_records: List[ExperimentTelemetryRecord],
    config: DiagnosisConfig | None = None,
) -> Dict[str, Any]:
    """Compare Phase 3 nearest-fingerprint baseline against Phase 4 Bayesian ablations."""
    cfg = config or DiagnosisConfig()

    # 1. Phase 3 Nearest-Fingerprint Baseline
    fp_engine = FingerprintInferenceEngine(model, sample_interval_sec=cfg.sample_interval_sec)
    fp_top1 = 0
    for rec in eval_records:
        res = fp_engine.infer(rec.samples)
        all_s = {"NORMAL": res.normal_fit, **res.hypothesis_fits}
        pred = max(all_s.items(), key=lambda kv: kv[1].log_likelihood)[0]
        if pred == rec.hypothesis_id:
            fp_top1 += 1

    # 2. Marginal Independent Bayes (uniform)
    marg_engine = BayesianDiagnosisEngine(model, config=cfg, likelihood_mode="marginal_independent")
    marg_res = evaluate_bayesian_engine(marg_engine, eval_records, prior_scheme="uniform")

    # 3. Covariance-Aware Gaussian Bayes (uniform — primary baseline)
    cov_engine = BayesianDiagnosisEngine(model, config=cfg, likelihood_mode="covariance_gaussian")
    cov_uniform_res = evaluate_bayesian_engine(cov_engine, eval_records, prior_scheme="uniform")

    # 4. Covariance-Aware Gaussian Bayes (operational prior)
    cov_op_res = evaluate_bayesian_engine(cov_engine, eval_records, prior_scheme="operational")

    # 5. Missing-telemetry robustness (10% and 25% signal drop)
    rng = random.Random(2026)
    missing_ablation: Dict[str, Any] = {}
    for drop_rate in (0.10, 0.25):
        masked_recs = [
            rec.model_copy(update={"samples": _mask_samples(rec.samples, drop_rate, rng)})
            for rec in eval_records
        ]
        m_res = evaluate_bayesian_engine(cov_engine, masked_recs, prior_scheme="uniform")
        missing_ablation[f"drop_{int(drop_rate * 100)}pct"] = {
            "top1_accuracy": m_res["top1_accuracy"],
            "top3_accuracy": m_res["top3_accuracy"],
            "log_loss": m_res["multiclass_log_loss"],
            "brier_score": m_res["brier_score"],
        }

    return {
        "phase3_nearest_fingerprint_baseline": {
            "top1_accuracy": round(fp_top1 / len(eval_records), 4),
        },
        "marginal_independent_bayes_uniform": {
            "top1_accuracy": marg_res["top1_accuracy"],
            "top3_accuracy": marg_res["top3_accuracy"],
            "log_loss": marg_res["multiclass_log_loss"],
            "brier_score": marg_res["brier_score"],
            "ece": marg_res["expected_calibration_error"],
        },
        "covariance_gaussian_bayes_uniform": cov_uniform_res,
        "covariance_gaussian_bayes_operational": {
            "top1_accuracy": cov_op_res["top1_accuracy"],
            "top3_accuracy": cov_op_res["top3_accuracy"],
            "log_loss": cov_op_res["multiclass_log_loss"],
            "brier_score": cov_op_res["brier_score"],
            "ece": cov_op_res["expected_calibration_error"],
        },
        "missing_telemetry_robustness": missing_ablation,
    }
