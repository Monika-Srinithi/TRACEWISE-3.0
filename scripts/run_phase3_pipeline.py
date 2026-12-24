"""Reproducible Phase 3 pipeline: live data collection, split validation, training, and held-out eval."""

from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path
from typing import List

from fault_injector.controller import FaultController
from fault_injector.ground_truth import GroundTruthStore
from logistics_platform.common.fault_hooks import DEFAULT_CONTROLLER_TOKEN
from scripts.run_local_platform import start_platform, stop_platform
from tracewise.twin.config import ALL_HYPOTHESES, SPLIT_SEED_RANGES, TwinConfig
from tracewise.twin.data_collector import LivePlatformCollector
from tracewise.twin.dataset_builder import (
    load_dataset_split,
    save_dataset_split,
    validate_split_isolation,
)
from tracewise.twin.evaluation import evaluate_fingerprint_model
from tracewise.twin.fingerprint_model import TwinFingerprintModel
from tracewise.twin.schemas import ExperimentTelemetryRecord
from tracewise.twin.training import train_fingerprint_model


def collect_split(
    collector: LivePlatformCollector,
    split: str,
    runs_per_hypothesis: int,
) -> List[ExperimentTelemetryRecord]:
    low_seed, _ = SPLIT_SEED_RANGES[split]
    records: List[ExperimentTelemetryRecord] = []
    run_idx = 0
    for hyp_id in ALL_HYPOTHESES:
        for _ in range(runs_per_hypothesis):
            seed = low_seed + run_idx
            rec = collector.run_experiment_and_collect(
                split=split,
                hypothesis_id=hyp_id,
                seed=seed,
                run_index=run_idx,
            )
            records.append(rec)
            run_idx += 1
    return records


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Phase 3 Twin Fingerprint pipeline.")
    parser.add_argument("--train-runs", type=int, default=3, help="Runs per hypothesis for train split")
    parser.add_argument("--cal-runs", type=int, default=2, help="Runs per hypothesis for calibration split")
    parser.add_argument("--eval-runs", type=int, default=2, help="Runs per hypothesis for evaluation split")
    parser.add_argument("--port-offset", type=int, default=700)
    parser.add_argument("--skip-collect", action="store_true", help="Reuse existing saved datasets")
    args = parser.parse_args()

    cfg = TwinConfig()
    ds_dir = cfg.datasets_dir
    art_dir = cfg.artifacts_dir
    art_dir.mkdir(parents=True, exist_ok=True)

    if not args.skip_collect:
        os.environ["TW_METRICS_WINDOW_SEC"] = "3.0"
        cfg = TwinConfig(recovery_settle_sec=1.0)
        platform_dir = Path("data/twin/live_platform")
        gt_db = Path("data/twin/ground_truth_collection.db")
        procs, urls = start_platform(data_dir=platform_dir, port_offset=args.port_offset)
        try:
            time.sleep(2.5)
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

            print(f"Collecting train ({args.train_runs}/hyp)...")
            train_recs = collect_split(collector, "train", args.train_runs)
            print(f"Collecting calibration ({args.cal_runs}/hyp)...")
            cal_recs = collect_split(collector, "calibration", args.cal_runs)
            print(f"Collecting evaluation ({args.eval_runs}/hyp)...")
            eval_recs = collect_split(collector, "evaluation", args.eval_runs)

            save_dataset_split(ds_dir / "train.json", "train", train_recs)
            save_dataset_split(ds_dir / "calibration.json", "calibration", cal_recs)
            save_dataset_split(ds_dir / "evaluation.json", "evaluation", eval_recs)
        finally:
            stop_platform(procs)
    else:
        train_recs = load_dataset_split(ds_dir / "train.json")
        cal_recs = load_dataset_split(ds_dir / "calibration.json")
        eval_recs = load_dataset_split(ds_dir / "evaluation.json")

    isolation_report = validate_split_isolation(train_recs, cal_recs, eval_recs)
    (art_dir / "split_isolation_report.json").write_text(
        json.dumps(isolation_report, indent=2), encoding="utf-8"
    )

    model = train_fingerprint_model(train_recs, config=cfg)
    model_path = model.save(art_dir / "twin_fingerprint_model.json")

    # Reload independently to verify serialization
    loaded_model = TwinFingerprintModel.load(model_path)
    eval_report = evaluate_fingerprint_model(loaded_model, eval_recs, sample_interval_sec=cfg.sample_interval_sec)
    (art_dir / "evaluation_report.json").write_text(
        json.dumps(eval_report, indent=2), encoding="utf-8"
    )

    print(
        json.dumps(
            {
                "train_count": len(train_recs),
                "calibration_count": len(cal_recs),
                "evaluation_count": len(eval_recs),
                "overall_nearest_fingerprint_match_rate": eval_report["overall_nearest_fingerprint_match_rate"],
                "normal_vs_fault": eval_report["normal_vs_fault_separation"],
                "single_vs_pair_separability": eval_report["single_vs_pair_mode_separability"],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
