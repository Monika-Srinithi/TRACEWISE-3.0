"""Phase 3 Research Validation Upgrade: expanded live dataset, covariance audit, and generalization comparison."""

from __future__ import annotations

import argparse
import json
import math
import os
import time
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np

from fault_injector.controller import FaultController
from fault_injector.ground_truth import GroundTruthStore
from logistics_platform.common.fault_hooks import DEFAULT_CONTROLLER_TOKEN
from logistics_platform.common.schemas import utc_now_iso
from scripts.run_local_platform import start_platform, stop_platform
from tracewise.twin.config import ALL_HYPOTHESES, PAIR_FAULTS, TwinConfig, pair_hypothesis_id
from tracewise.twin.data_collector import LivePlatformCollector
from tracewise.twin.dataset_builder import (
    load_dataset_split,
    save_dataset_split,
    validate_split_isolation,
)
from tracewise.twin.evaluation import evaluate_fingerprint_model
from tracewise.twin.feature_extractor import FeatureExtractor
from tracewise.twin.fingerprint_model import MODEL_FEATURES, TwinFingerprintModel
from tracewise.twin.inference import FingerprintInferenceEngine
from tracewise.twin.schemas import ExperimentTelemetryRecord
from tracewise.twin.training import train_fingerprint_model

EXPANDED_SEEDS = {
    "train": 11_000,
    "calibration": 21_000,
    "evaluation": 31_000,
}


def _wilson_ci(successes: int, total: int, z: float = 1.96) -> Tuple[float, float]:
    if total == 0:
        return (0.0, 0.0)
    p = successes / total
    denom = 1.0 + z * z / total
    center = (p + z * z / (2.0 * total)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + z * z / (4.0 * total)) / total)) / denom
    return (round(max(0.0, center - half), 4), round(min(1.0, center + half), 4))


def collect_expanded_split(split: str, runs_per_hyp: int, port_offset: int) -> Path:
    os.environ["TW_METRICS_WINDOW_SEC"] = "2.2"
    cfg = TwinConfig(
        sample_interval_sec=0.3,
        samples_per_run=3,
        recovery_settle_sec=0.7,
        datasets_dir=Path("data/twin/datasets_expanded"),
    )
    platform_dir = Path(f"data/twin/live_platform_exp_{split}")
    gt_db = Path(f"data/twin/gt_exp_{split}.db")
    procs, urls = start_platform(data_dir=platform_dir, port_offset=port_offset)
    try:
        time.sleep(2.0)
        store = GroundTruthStore(gt_db)
        ctrl = FaultController(
            store=store,
            service_urls={
                "producer": urls["producer"],
                "broker": urls["broker"],
                "consumer": urls["consumer"],
                "schema_validator": urls["schema_validator"],
                "processor": urls["processor"],
            },
            controller_token=DEFAULT_CONTROLLER_TOKEN,
        )
        collector = LivePlatformCollector(
            telemetry_url=urls["telemetry"],
            broker_url=urls["broker"],
            fault_controller=ctrl,
            config=cfg,
        )

        base_seed = EXPANDED_SEEDS[split]
        records: List[ExperimentTelemetryRecord] = []
        idx = 0
        for hyp_id in ALL_HYPOTHESES:
            for _ in range(runs_per_hyp):
                seed = base_seed + idx
                rec = collector.run_experiment_and_collect(
                    split=split,
                    hypothesis_id=hyp_id,
                    seed=seed,
                    run_index=1000 + idx,
                )
                records.append(rec)
                idx += 1

        out_path = save_dataset_split(
            cfg.datasets_dir / f"{split}.json",
            split,
            records,
            metadata={"runs_per_hypothesis": runs_per_hyp, "base_seed": base_seed},
        )
        return out_path
    finally:
        stop_platform(procs)


def audit_covariance_conditioning(model: TwinFingerprintModel) -> Dict[str, Any]:
    conds: Dict[str, float] = {}
    min_eigs: Dict[str, float] = {}
    for hyp_id, fp in model.fingerprints.items():
        cov = np.asarray(fp.cov_matrix, dtype=float)
        eigs = np.linalg.eigvalsh(cov)
        min_e = float(np.min(eigs))
        max_e = float(np.max(eigs))
        conds[hyp_id] = round(max_e / max(min_e, 1e-12), 2)
        min_eigs[hyp_id] = round(min_e, 4)
    vals = list(conds.values())
    return {
        "feature_dim": len(model.feature_names),
        "sample_count_per_hyp": {k: fp.sample_count for k, fp in model.fingerprints.items()},
        "mean_condition_number": round(float(np.mean(vals)), 2),
        "max_condition_number": round(float(np.max(vals)), 2),
        "per_hypothesis_condition_number": conds,
        "per_hypothesis_min_eigenvalue": min_eigs,
    }


def calibrate_shrinkage_on_cal_split(
    train_recs: List[ExperimentTelemetryRecord],
    cal_recs: List[ExperimentTelemetryRecord],
) -> Dict[str, Any]:
    """Select cov_shrinkage using calibration split ONLY (never evaluation)."""
    candidates = [0.25, 0.50, 0.70, 0.85, 0.95]
    results: List[Dict[str, Any]] = []
    for lam in candidates:
        cfg = TwinConfig(cov_shrinkage=lam, model_version=f"twin-fp-v2-lam{lam}")
        m = train_fingerprint_model(train_recs, config=cfg)
        eng = FingerprintInferenceEngine(m, sample_interval_sec=0.3)
        matches = 0
        true_fits: List[float] = []
        for rec in cal_recs:
            res = eng.infer(rec.samples)
            all_scores = {"NORMAL": res.normal_fit, **res.hypothesis_fits}
            best = max(all_scores.items(), key=lambda kv: kv[1].log_likelihood)[0]
            if best == rec.hypothesis_id:
                matches += 1
            if rec.hypothesis_id in all_scores:
                true_fits.append(all_scores[rec.hypothesis_id].normalized_fit_score)
        results.append(
            {
                "cov_shrinkage": lam,
                "cal_match_rate": round(matches / len(cal_recs), 4),
                "cal_mean_true_fit": round(float(np.mean(true_fits)), 4),
            }
        )
    best_cfg = max(results, key=lambda r: (r["cal_match_rate"], r["cal_mean_true_fit"]))
    return {"candidates": results, "selected_cov_shrinkage": best_cfg["cov_shrinkage"]}


def validate_pair_non_additivity(
    eval_recs: List[ExperimentTelemetryRecord],
    model: TwinFingerprintModel,
) -> Dict[str, Any]:
    """Compare observed pair-fault feature vectors against additive reference on independent eval runs."""
    fe = FeatureExtractor(feature_version=model.feature_version, sample_interval_sec=0.3)
    by_hyp: Dict[str, np.ndarray] = {}
    grouped: Dict[str, List[np.ndarray]] = defaultdict(list)

    for rec in eval_recs:
        fv = fe.extract(rec.samples, normal_medians=model.normal_medians)
        vec = np.array(
            [
                (float(fv.values[k]) - model.normal_medians[k]) / model.normal_scales[k]
                if fv.values.get(k) is not None
                else 0.0
                for k in MODEL_FEATURES
            ],
            dtype=float,
        )
        grouped[rec.hypothesis_id].append(vec)

    for k, vecs in grouped.items():
        by_hyp[k] = np.vstack(vecs)

    norm_mean = np.mean(by_hyp["NORMAL"], axis=0)
    pair_report: Dict[str, Any] = {}
    for f1, f2 in PAIR_FAULTS:
        pid = pair_hypothesis_id(f1, f2)
        if pid not in by_hyp or f1 not in by_hyp or f2 not in by_hyp:
            continue
        p_mat = by_hyp[pid]
        p_mean = np.mean(p_mat, axis=0)
        d_pair = p_mean - norm_mean
        d_add = (np.mean(by_hyp[f1], axis=0) - norm_mean) + (np.mean(by_hyp[f2], axis=0) - norm_mean)

        diff_norm = float(np.linalg.norm(d_pair - d_add))
        add_norm = max(float(np.linalg.norm(d_add)), 1e-6)
        rel_dev = diff_norm / add_norm

        # Per-sample distances to pair mean vs additive reference
        dists_to_pair_mean = [float(np.linalg.norm(x - p_mean)) for x in p_mat]
        dists_to_add_ref = [float(np.linalg.norm(x - (norm_mean + d_add))) for x in p_mat]
        closer_to_joint = sum(1 for dp, da in zip(dists_to_pair_mean, dists_to_add_ref) if dp < da)

        pair_report[pid] = {
            "eval_n": len(p_mat),
            "l2_deviation_from_additive": round(diff_norm, 4),
            "relative_non_additivity": round(rel_dev, 4),
            "mean_dist_to_joint_mean": round(float(np.mean(dists_to_pair_mean)), 4),
            "mean_dist_to_additive_ref": round(float(np.mean(dists_to_add_ref)), 4),
            "fraction_closer_to_joint": round(closer_to_joint / len(p_mat), 4),
        }
    return pair_report


def run_analysis() -> None:
    out_dir = Path("artifacts/twin_v2")
    out_dir.mkdir(parents=True, exist_ok=True)

    # Load original baseline artifacts (preserved untouched)
    orig_ds = Path("data/twin/datasets")
    orig_train = load_dataset_split(orig_ds / "train.json")
    orig_cal = load_dataset_split(orig_ds / "calibration.json")
    orig_eval = load_dataset_split(orig_ds / "evaluation.json")
    orig_model = TwinFingerprintModel.load(Path("artifacts/twin/twin_fingerprint_model.json"))

    # Load expanded datasets
    exp_ds = Path("data/twin/datasets_expanded")
    exp_train = load_dataset_split(exp_ds / "train.json")
    exp_cal = load_dataset_split(exp_ds / "calibration.json")
    exp_eval = load_dataset_split(exp_ds / "evaluation.json")

    # 1. Dataset Integrity Audit & Manifest (checking both internal split isolation & cross-dataset disjointness)
    exp_isolation = validate_split_isolation(exp_train, exp_cal, exp_eval)
    orig_ids = {r.experiment_id for r in (orig_train + orig_cal + orig_eval)}
    exp_ids = {r.experiment_id for r in (exp_train + exp_cal + exp_eval)}
    orig_seeds = {r.seed for r in (orig_train + orig_cal + orig_eval)}
    exp_seeds = {r.seed for r in (exp_train + exp_cal + exp_eval)}

    manifest = {
        "generated_at": utc_now_iso(),
        "original_baseline": {
            "train": len(orig_train),
            "calibration": len(orig_cal),
            "evaluation": len(orig_eval),
            "total": len(orig_ids),
        },
        "expanded_dataset": exp_isolation,
        "cross_dataset_experiment_id_overlap": len(orig_ids.intersection(exp_ids)),
        "cross_dataset_seed_overlap": len(orig_seeds.intersection(exp_seeds)),
    }
    (out_dir / "dataset_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    # 2. Covariance conditioning audit: original vs expanded
    cov_audit_orig = audit_covariance_conditioning(orig_model)

    # 3. Calibrate shrinkage on expanded calibration split ONLY
    cal_shrink = calibrate_shrinkage_on_cal_split(exp_train, exp_cal)
    best_lam = cal_shrink["selected_cov_shrinkage"]

    # 4. Train expanded-data models (original shrinkage 0.70 vs calibrated shrinkage)
    exp_model_orig_lam = train_fingerprint_model(
        exp_train, config=TwinConfig(cov_shrinkage=0.70, model_version="twin-fp-v2-origlam", sample_interval_sec=0.3)
    )
    exp_model_orig_lam.save(out_dir / "twin_fingerprint_model_exp_origlam.json")

    exp_model_cal = train_fingerprint_model(
        exp_train, config=TwinConfig(cov_shrinkage=best_lam, model_version="twin-fp-v2-calibrated", sample_interval_sec=0.3)
    )
    exp_model_cal.save(out_dir / "twin_fingerprint_model_v2.json")
    cov_audit_v2 = audit_covariance_conditioning(exp_model_cal)

    # 5. Evaluate all 3 models on the untouched 160-run expanded evaluation set
    eval_orig_on_exp = evaluate_fingerprint_model(orig_model, exp_eval, sample_interval_sec=0.3)
    eval_exp_origlam = evaluate_fingerprint_model(exp_model_orig_lam, exp_eval, sample_interval_sec=0.3)
    eval_exp_cal = evaluate_fingerprint_model(exp_model_cal, exp_eval, sample_interval_sec=0.3)

    # Add Wilson 95% CI to overall & per-class accuracy for v2
    n_ev = eval_exp_cal["eval_record_count"]
    k_ev = int(round(eval_exp_cal["overall_nearest_fingerprint_match_rate"] * n_ev))
    eval_exp_cal["overall_accuracy_wilson_95ci"] = list(_wilson_ci(k_ev, n_ev))

    # 6. Validate pair-fault non-additivity on independent expanded evaluation runs
    non_add_eval = validate_pair_non_additivity(exp_eval, exp_model_cal)

    summary = {
        "covariance_audit": {"original_3_shot": cov_audit_orig, "expanded_10_shot_v2": cov_audit_v2},
        "calibration_shrinkage_selection": cal_shrink,
        "comparison_on_untouched_expanded_eval_160": {
            "original_baseline_model": {
                "overall_match_rate": eval_orig_on_exp["overall_nearest_fingerprint_match_rate"],
                "normal_vs_fault": eval_orig_on_exp["normal_vs_fault_separation"],
                "single_vs_pair": eval_orig_on_exp["single_vs_pair_mode_separability"],
            },
            "expanded_train_orig_shrinkage": {
                "overall_match_rate": eval_exp_origlam["overall_nearest_fingerprint_match_rate"],
                "normal_vs_fault": eval_exp_origlam["normal_vs_fault_separation"],
                "single_vs_pair": eval_exp_origlam["single_vs_pair_mode_separability"],
            },
            "expanded_train_calibrated_shrinkage": {
                "overall_match_rate": eval_exp_cal["overall_nearest_fingerprint_match_rate"],
                "wilson_95ci": eval_exp_cal["overall_accuracy_wilson_95ci"],
                "normal_vs_fault": eval_exp_cal["normal_vs_fault_separation"],
                "single_vs_pair": eval_exp_cal["single_vs_pair_mode_separability"],
                "missing_telemetry_sensitivity": eval_exp_cal["missing_telemetry_sensitivity"],
            },
        },
        "pair_non_additivity_validation": non_add_eval,
    }
    (out_dir / "validation_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    (out_dir / "evaluation_report_v2.json").write_text(json.dumps(eval_exp_cal, indent=2), encoding="utf-8")
    print(json.dumps(summary["comparison_on_untouched_expanded_eval_160"], indent=2))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--stage",
        choices=["collect-train", "collect-cal", "collect-eval", "analyze"],
        required=True,
    )
    parser.add_argument("--port-offset", type=int, default=800)
    args = parser.parse_args()

    if args.stage == "collect-train":
        p = collect_expanded_split("train", 10, args.port_offset)
        print(f"Saved {p}")
    elif args.stage == "collect-cal":
        p = collect_expanded_split("calibration", 5, args.port_offset)
        print(f"Saved {p}")
    elif args.stage == "collect-eval":
        p = collect_expanded_split("evaluation", 10, args.port_offset)
        print(f"Saved {p}")
    elif args.stage == "analyze":
        run_analysis()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
