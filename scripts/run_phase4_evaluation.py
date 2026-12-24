"""Run Phase 4 Bayesian Differential Diagnosis evaluation and ablation studies."""

from __future__ import annotations

import json
from pathlib import Path

from tracewise.diagnosis.config import DiagnosisConfig
from tracewise.diagnosis.evaluation import run_ablation_suite
from tracewise.twin.dataset_builder import load_dataset_split
from tracewise.twin.fingerprint_model import TwinFingerprintModel


def main() -> int:
    cfg = DiagnosisConfig()
    model = TwinFingerprintModel.load(cfg.model_path)
    eval_records = load_dataset_split(Path("data/twin/datasets_expanded/evaluation.json"))

    report = run_ablation_suite(model, eval_records, config=cfg)

    out_dir = Path("artifacts/diagnosis")
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "phase4_evaluation_report.json"
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    cov_res = report["covariance_gaussian_bayes_uniform"]
    print(
        json.dumps(
            {
                "phase3_nearest_fingerprint_top1": report["phase3_nearest_fingerprint_baseline"]["top1_accuracy"],
                "marginal_bayes_uniform": report["marginal_independent_bayes_uniform"],
                "covariance_bayes_uniform_summary": {
                    "top1_accuracy": cov_res["top1_accuracy"],
                    "top1_wilson_95ci": cov_res["top1_wilson_95ci"],
                    "top3_accuracy": cov_res["top3_accuracy"],
                    "multiclass_log_loss": cov_res["multiclass_log_loss"],
                    "brier_score": cov_res["brier_score"],
                    "expected_calibration_error": cov_res["expected_calibration_error"],
                    "normal_vs_fault": cov_res["normal_vs_fault_discrimination"],
                    "single_vs_pair_mode_accuracy": cov_res["single_vs_pair_mode_accuracy"],
                },
                "covariance_bayes_operational": report["covariance_gaussian_bayes_operational"],
                "missing_telemetry_robustness": report["missing_telemetry_robustness"],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
