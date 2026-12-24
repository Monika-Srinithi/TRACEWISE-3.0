"""Phase 5 pipeline: independent calibration cohort, unknown-fault cohort, calibration, and evaluation."""

from __future__ import annotations

import argparse
import json
import os
import random
import subprocess
import sys
import time
from pathlib import Path
from typing import Dict, List

import httpx

from fault_injector.controller import FaultController
from fault_injector.ground_truth import GroundTruthStore
from logistics_platform.common.fault_hooks import DEFAULT_CONTROLLER_TOKEN
from logistics_platform.common.schemas import utc_now_iso
from scripts.run_local_platform import start_platform, stop_platform, wait_for_health
from tracewise.abstention.abstention_gate import VerifiedDiagnosisGate
from tracewise.abstention.calibration import (
    build_calibration_artifact,
    save_calibration_artifact,
)
from tracewise.abstention.config import AbstentionConfig
from tracewise.abstention.evaluation import (
    evaluate_known_cohort,
    evaluate_stress_cohorts,
    evaluate_unknown_cohort,
)
from tracewise.diagnosis.bayesian_engine import BayesianDiagnosisEngine
from tracewise.diagnosis.evaluation import evaluate_bayesian_engine
from tracewise.twin.config import ALL_HYPOTHESES, TwinConfig
from tracewise.twin.data_collector import LivePlatformCollector
from tracewise.twin.dataset_builder import load_dataset_split, save_dataset_split
from tracewise.twin.fingerprint_model import TwinFingerprintModel
from tracewise.twin.inference import FingerprintInferenceEngine
from tracewise.twin.schemas import ExperimentTelemetryRecord, TelemetrySample


def collect_conformal_cal_cohort(runs_per_hyp: int, port_offset: int) -> Path:
    os.environ["TW_METRICS_WINDOW_SEC"] = "2.2"
    cfg = TwinConfig(
        sample_interval_sec=0.3,
        samples_per_run=3,
        recovery_settle_sec=0.6,
    )
    platform_dir = Path("data/abstention/live_platform_cal")
    gt_db = Path("data/abstention/gt_conformal_cal.db")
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

        records: List[ExperimentTelemetryRecord] = []
        base_seed = 41_000
        idx = 0
        for hyp_id in ALL_HYPOTHESES:
            for _ in range(runs_per_hyp):
                seed = base_seed + idx
                # Temporarily use calibration seed range check bypass via direct collection helper
                exp_id = f"EXP_CCAL_{idx:04d}_{seed}"
                from tracewise.twin.data_collector import sample_fault_specs_for_hypothesis
                from fault_injector.catalogue import CreateExperimentRequest

                specs = sample_fault_specs_for_hypothesis(hyp_id, seed)
                mode = "NORMAL" if not specs else ("PAIR" if len(specs) == 2 else "SINGLE")
                faults_meta = []
                started_at = utc_now_iso()
                samples: List[TelemetrySample] = []

                with httpx.Client(timeout=5.0) as client:
                    if specs:
                        exp = ctrl.create_experiment(
                            CreateExperimentRequest(experiment_id=exp_id, faults=specs, seed=seed)
                        )
                        faults_meta = exp["faults"]
                        ctrl.start_experiment(exp_id)
                        time.sleep(0.5)
                    try:
                        for i in range(cfg.samples_per_run):
                            samples.append(collector.collect_sample(client))
                            if i < cfg.samples_per_run - 1:
                                time.sleep(cfg.sample_interval_sec)
                    finally:
                        if specs:
                            ctrl.stop_experiment(exp_id)
                            time.sleep(cfg.recovery_settle_sec)

                records.append(
                    ExperimentTelemetryRecord(
                        experiment_id=exp_id,
                        split="calibration",
                        hypothesis_id=hyp_id,
                        mode=mode,  # type: ignore[arg-type]
                        seed=seed,
                        faults=faults_meta,
                        collection_started_at=started_at,
                        collection_ended_at=utc_now_iso(),
                        feature_version=cfg.feature_version,
                        platform_config={"cohort": "conformal_calibration_independent"},
                        samples=samples,
                    )
                )
                idx += 1

        out_path = save_dataset_split(
            Path("data/abstention/conformal_calibration_cohort.json"),
            "conformal_calibration",
            records,
            metadata={"runs_per_hypothesis": runs_per_hyp, "base_seed": base_seed},
        )
        return out_path
    finally:
        stop_platform(procs)


def collect_unknown_fault_cohort(runs_per_scenario: int, port_offset: int) -> Path:
    os.environ["TW_METRICS_WINDOW_SEC"] = "2.2"
    cfg = TwinConfig(sample_interval_sec=0.3, samples_per_run=3, recovery_settle_sec=0.7)
    platform_dir = Path("data/abstention/live_platform_unknown")
    gt_db = Path("data/abstention/gt_unknown.db")
    procs, urls = start_platform(data_dir=platform_dir, port_offset=port_offset)
    hdr = {"x-fault-controller-token": DEFAULT_CONTROLLER_TOKEN}

    def _clear_all(client: httpx.Client) -> None:
        for svc in ("producer", "broker", "consumer", "processor"):
            try:
                client.delete(f"{urls[svc]}/_control/fault", headers=hdr, timeout=2.0)
            except Exception:
                pass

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

        records: List[ExperimentTelemetryRecord] = []
        base_seed = 51_000
        idx = 0
        scenarios = [
            "UNKNOWN::triple_fault",
            "UNKNOWN::validator_unavailable",
            "UNKNOWN::extreme_processor_regime",
            "UNKNOWN::oscillating_latency",
        ]

        with httpx.Client(timeout=5.0) as client:
            for scen in scenarios:
                for _ in range(runs_per_scenario):
                    seed = base_seed + idx
                    rng = random.Random(seed)
                    exp_id = f"EXP_UNK_{idx:04d}_{seed}"
                    started_at = utc_now_iso()
                    samples: List[TelemetrySample] = []

                    try:
                        if scen == "UNKNOWN::triple_fault":
                            client.post(f"{urls['broker']}/_control/fault", json={"visibility_delay_sec": 2.5, "seed": seed}, headers=hdr)
                            client.post(f"{urls['consumer']}/_control/fault", json={"delay_ms": 250.0, "seed": seed}, headers=hdr)
                            client.post(f"{urls['processor']}/_control/fault", json={"delay_ms": 250.0, "seed": seed}, headers=hdr)
                            time.sleep(0.6)
                        elif scen == "UNKNOWN::validator_unavailable":
                            # Terminate schema_validator briefly to create genuine service unavailability
                            for name, p in procs:
                                if name == "schema_validator" and p.poll() is None:
                                    p.terminate()
                                    p.wait(timeout=5.0)
                                    break
                            time.sleep(0.6)
                        elif scen == "UNKNOWN::extreme_processor_regime":
                            client.post(f"{urls['processor']}/_control/fault", json={"delay_ms": round(rng.uniform(1100.0, 1400.0), 1), "seed": seed}, headers=hdr)
                            client.post(f"{urls['producer']}/_control/fault", json={"corruption_rate": 0.9, "seed": seed}, headers=hdr)
                            time.sleep(0.6)
                        elif scen == "UNKNOWN::oscillating_latency":
                            client.post(f"{urls['processor']}/_control/fault", json={"delay_ms": 850.0, "seed": seed}, headers=hdr)
                            time.sleep(0.4)

                        for i in range(cfg.samples_per_run):
                            if scen == "UNKNOWN::oscillating_latency":
                                d_ms = 50.0 if i % 2 == 1 else 900.0
                                client.post(f"{urls['processor']}/_control/fault", json={"delay_ms": d_ms, "seed": seed}, headers=hdr)
                            samples.append(collector.collect_sample(client))
                            if i < cfg.samples_per_run - 1:
                                time.sleep(cfg.sample_interval_sec)
                    finally:
                        _clear_all(client)
                        if scen == "UNKNOWN::validator_unavailable":
                            # Respawn schema_validator cleanly
                            env = os.environ.copy()
                            env["TW_DATA_DIR"] = str(platform_dir)
                            env["TW_TELEMETRY_URL"] = urls["telemetry"]
                            val_port = 8004 + port_offset
                            new_p = subprocess.Popen(
                                [sys.executable, "-m", "uvicorn", "logistics_platform.schema_validator.app:app", "--host", "127.0.0.1", "--port", str(val_port), "--log-level", "warning"],
                                env=env,
                            )
                            for k_idx, (n, _) in enumerate(procs):
                                if n == "schema_validator":
                                    procs[k_idx] = ("schema_validator", new_p)
                                    break
                            wait_for_health(urls["schema_validator"], timeout_sec=15.0)
                        time.sleep(cfg.recovery_settle_sec)

                    records.append(
                        ExperimentTelemetryRecord(
                            experiment_id=exp_id,
                            split="evaluation",
                            hypothesis_id=scen,
                            mode="SINGLE",  # placeholder schema field; actual ground truth is UNKNOWN::*
                            seed=seed,
                            faults=[{"fault_type": scen}],
                            collection_started_at=started_at,
                            collection_ended_at=utc_now_iso(),
                            feature_version=cfg.feature_version,
                            platform_config={"cohort": "unknown_out_of_model"},
                            samples=samples,
                        )
                    )
                    idx += 1

        out_path = save_dataset_split(
            Path("data/abstention/unknown_fault_cohort.json"),
            "unknown_evaluation",
            records,
            metadata={"runs_per_scenario": runs_per_scenario, "base_seed": base_seed, "scenarios": scenarios},
        )
        return out_path
    finally:
        stop_platform(procs)


def run_calibration_and_evaluation() -> None:
    cfg = AbstentionConfig()
    model = TwinFingerprintModel.load(cfg.model_path)
    cal_path = Path("data/abstention/conformal_calibration_cohort.json")
    cal_records = load_dataset_split(cal_path)
    known_eval = load_dataset_split(Path("data/twin/datasets_expanded/evaluation.json"))
    unknown_eval = load_dataset_split(Path("data/abstention/unknown_fault_cohort.json"))

    # Build primary conformal calibration artifact (mahalanobis_norm)
    cal_primary = build_calibration_artifact(
        model=model,
        model_path=cfg.model_path,
        cal_records=cal_records,
        dataset_path=cal_path,
        nonconformity_method="mahalanobis_norm",
        calibration_version="conformal-cal-v1.0",
    )
    save_calibration_artifact(cal_primary, cfg.calibration_path)

    # Build ablation conformal calibration artifact (neg_log_likelihood_per_dim)
    cal_nll = build_calibration_artifact(
        model=model,
        model_path=cfg.model_path,
        cal_records=cal_records,
        dataset_path=cal_path,
        nonconformity_method="neg_log_likelihood_per_dim",
        calibration_version="conformal-cal-v1.0-nll",
    )
    save_calibration_artifact(cal_nll, Path("artifacts/abstention/conformal_calibration_nll.json"))

    gate_primary = VerifiedDiagnosisGate(
        model=model, calibration=cal_primary, config=cfg, model_path=cfg.model_path
    )
    gate_nll = VerifiedDiagnosisGate(
        model=model, calibration=cal_nll, config=cfg, model_path=cfg.model_path
    )

    # Baselines A & B (no abstention) on known + unknown
    bayes_eng = BayesianDiagnosisEngine(model)
    bayes_known = evaluate_bayesian_engine(bayes_eng, known_eval, prior_scheme="uniform")

    # Unknown false acceptance for Phase 4 closed-world Bayes (always accepts 100% of sufficient-coverage unknowns)
    bayes_unk_accepted = sum(
        1 for r in unknown_eval if bayes_eng.diagnose_samples(r.samples).status == "OK"
    )

    report = {
        "calibration_manifest": cal_primary.manifest.model_dump(),
        "baselines_without_abstention": {
            "phase4_bayes_known_top1": bayes_known["top1_accuracy"],
            "phase4_bayes_unknown_false_acceptance_rate": round(bayes_unk_accepted / len(unknown_eval), 4),
        },
        "primary_mahalanobis_alpha_0.05": {
            "known_cohort": evaluate_known_cohort(gate_primary, known_eval, alpha=0.05),
            "unknown_cohort": evaluate_unknown_cohort(gate_primary, unknown_eval, alpha=0.05),
            "stress_cohorts": evaluate_stress_cohorts(gate_primary, known_eval, alpha=0.05),
        },
        "primary_mahalanobis_alpha_0.10": {
            "known_cohort": evaluate_known_cohort(gate_primary, known_eval, alpha=0.10),
            "unknown_cohort": evaluate_unknown_cohort(gate_primary, unknown_eval, alpha=0.10),
        },
        "ablation_nll_per_dim_alpha_0.05": {
            "known_cohort": evaluate_known_cohort(gate_nll, known_eval, alpha=0.05),
            "unknown_cohort": evaluate_unknown_cohort(gate_nll, unknown_eval, alpha=0.05),
        },
    }

    out_path = Path("artifacts/abstention/phase5_evaluation_report.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    p05 = report["primary_mahalanobis_alpha_0.05"]
    print(
        json.dumps(
            {
                "cal_runs": cal_primary.manifest.total_calibration_runs,
                "known_alpha_0.05": {
                    "acceptance_rate": p05["known_cohort"]["acceptance_rate"],
                    "accepted_accuracy": p05["known_cohort"]["accepted_accuracy"],
                    "selective_risk": p05["known_cohort"]["selective_risk"],
                    "empirical_coverage": p05["known_cohort"]["empirical_marginal_coverage"],
                    "mean_set_size": p05["known_cohort"]["mean_prediction_set_size"],
                },
                "unknown_alpha_0.05": {
                    "strict_unknown_detection": p05["unknown_cohort"]["unknown_detection_rate_strict"],
                    "total_abstention": p05["unknown_cohort"]["unknown_abstention_rate_total"],
                    "false_acceptance": p05["unknown_cohort"]["unknown_false_acceptance_rate"],
                },
                "phase4_bayes_unknown_false_acceptance": report["baselines_without_abstention"][
                    "phase4_bayes_unknown_false_acceptance_rate"
                ],
            },
            indent=2,
        )
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", choices=["collect-cal", "collect-unknown", "evaluate"], required=True)
    parser.add_argument("--cal-runs", type=int, default=20)
    parser.add_argument("--unknown-runs", type=int, default=5)
    parser.add_argument("--port-offset", type=int, default=850)
    args = parser.parse_args()

    if args.stage == "collect-cal":
        p = collect_conformal_cal_cohort(args.cal_runs, args.port_offset)
        print(f"Saved {p}")
    elif args.stage == "collect-unknown":
        p = collect_unknown_fault_cohort(args.unknown_runs, args.port_offset + 20)
        print(f"Saved {p}")
    elif args.stage == "evaluate":
        run_calibration_and_evaluation()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
