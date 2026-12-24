"""Live telemetry data collector for normal baseline and controlled fault experiments."""

from __future__ import annotations

import random
import time
from typing import Any, Dict, List, Optional, Tuple

import httpx

from fault_injector.catalogue import CreateExperimentRequest, FaultSpec
from fault_injector.controller import FaultController
from logistics_platform.common.schemas import utc_now_iso
from tracewise.twin.config import PAIR_FAULTS, SINGLE_FAULTS, SPLIT_SEED_RANGES, TwinConfig, pair_hypothesis_id
from tracewise.twin.schemas import ExperimentTelemetryRecord, TelemetrySample


def sample_fault_specs_for_hypothesis(hypothesis_id: str, seed: int) -> List[FaultSpec]:
    """Deterministically sample bounded fault parameters for a hypothesis using seed."""
    rng = random.Random(seed)

    def _spec(ftype: str) -> FaultSpec:
        if ftype == "producer_slowdown":
            return FaultSpec(
                fault_type=ftype,
                parameters={"interval_multiplier": round(rng.uniform(7.0, 14.0), 2), "delay_ms": 0.0},
            )
        if ftype == "broker_backlog":
            return FaultSpec(
                fault_type=ftype,
                parameters={"visibility_delay_sec": round(rng.uniform(1.8, 4.0), 2)},
            )
        if ftype == "consumer_slowdown":
            return FaultSpec(
                fault_type=ftype,
                parameters={"delay_ms": round(rng.uniform(180.0, 420.0), 1)},
            )
        if ftype == "schema_corruption":
            return FaultSpec(
                fault_type=ftype,
                parameters={"corruption_rate": round(rng.uniform(0.6, 1.0), 2)},
            )
        if ftype == "processor_slowdown":
            return FaultSpec(
                fault_type=ftype,
                parameters={"delay_ms": round(rng.uniform(180.0, 420.0), 1)},
            )
        raise ValueError(f"Unsupported fault type: {ftype}")

    if hypothesis_id == "NORMAL":
        return []
    if hypothesis_id in SINGLE_FAULTS:
        return [_spec(hypothesis_id)]
    if hypothesis_id.startswith("PAIR::"):
        pair_str = hypothesis_id[len("PAIR::") :]
        f1, f2 = pair_str.split("+", 1)
        return [_spec(f1), _spec(f2)]
    raise ValueError(f"Unknown hypothesis_id: {hypothesis_id}")


class LivePlatformCollector:
    """Collects genuine operational telemetry snapshots from the running Phase 1 platform."""

    def __init__(
        self,
        *,
        telemetry_url: str,
        broker_url: str,
        fault_controller: FaultController,
        config: Optional[TwinConfig] = None,
    ) -> None:
        self.telemetry_url = telemetry_url.rstrip("/")
        self.broker_url = broker_url.rstrip("/")
        self.fault_controller = fault_controller
        self.config = config or TwinConfig()

    def collect_sample(self, client: httpx.Client) -> TelemetrySample:
        snap = client.get(f"{self.telemetry_url}/snapshot", params={"refresh": "true"}, timeout=5.0).json()
        bm = client.get(f"{self.broker_url}/streams/shipment_events/metrics", timeout=3.0).json()
        sm = snap.get("services_metrics", {})
        sh = snap.get("services_health", {})

        unhealthy = sum(1 for v in sh.values() if v.get("status") != "UP")
        prod = sm.get("producer", {})
        cons = sm.get("consumer", {})
        val = sm.get("schema_validator", {})
        proc = sm.get("processor", {})

        return TelemetrySample(
            observation_timestamp=snap.get("observation_timestamp", utc_now_iso()),
            producer_throughput_rps=prod.get("throughput_rps"),
            producer_generated_count=prod.get("extra", {}).get("generated_count"),
            broker_pending_count=bm.get("pending_count"),
            broker_dead_letter_count=bm.get("dead_letter_count"),
            broker_queue_backlog=bm.get("queue_backlog"),
            consumer_throughput_rps=cons.get("throughput_rps"),
            consumer_latency_p50_ms=cons.get("latency_p50_ms"),
            consumer_latency_p95_ms=cons.get("latency_p95_ms"),
            consumer_latency_p99_ms=cons.get("latency_p99_ms"),
            consumer_error_rate=cons.get("error_rate"),
            validator_error_rate=val.get("error_rate"),
            validator_invalid_count=val.get("extra", {}).get("invalid_count"),
            processor_throughput_rps=proc.get("throughput_rps"),
            processor_latency_p50_ms=proc.get("latency_p50_ms"),
            processor_latency_p95_ms=proc.get("latency_p95_ms"),
            processor_latency_p99_ms=proc.get("latency_p99_ms"),
            processor_db_latency_avg_ms=proc.get("extra", {}).get("db_latency_avg_ms"),
            unhealthy_service_count=float(unhealthy),
        )

    def run_experiment_and_collect(
        self,
        *,
        split: str,
        hypothesis_id: str,
        seed: int,
        run_index: int,
        samples_per_run: Optional[int] = None,
        sample_interval_sec: Optional[float] = None,
    ) -> ExperimentTelemetryRecord:
        low, high = SPLIT_SEED_RANGES[split]
        if not (low <= seed <= high):
            raise ValueError(f"Seed {seed} outside allowed range [{low}, {high}] for split {split!r}")

        n_samples = samples_per_run or self.config.samples_per_run
        interval = sample_interval_sec or self.config.sample_interval_sec
        prefix = {"train": "TRN", "calibration": "CAL", "evaluation": "EVL"}[split]
        exp_id = f"EXP_{prefix}_{run_index:04d}_{seed}"

        specs = sample_fault_specs_for_hypothesis(hypothesis_id, seed)
        mode = "NORMAL" if not specs else ("PAIR" if len(specs) == 2 else "SINGLE")
        faults_meta: List[Dict[str, Any]] = []

        started_at = utc_now_iso()
        samples: List[TelemetrySample] = []

        with httpx.Client(timeout=5.0) as client:
            if specs:
                exp = self.fault_controller.create_experiment(
                    CreateExperimentRequest(experiment_id=exp_id, faults=specs, seed=seed)
                )
                faults_meta = exp["faults"]
                self.fault_controller.start_experiment(exp_id)
                # Allow one interval for the injected fault to manifest in services
                time.sleep(max(0.5, interval))
            try:
                for i in range(n_samples):
                    samples.append(self.collect_sample(client))
                    if i < n_samples - 1:
                        time.sleep(interval)
            finally:
                if specs:
                    self.fault_controller.stop_experiment(exp_id)
                    time.sleep(self.config.recovery_settle_sec)

        ended_at = utc_now_iso()
        return ExperimentTelemetryRecord(
            experiment_id=exp_id,
            split=split,  # type: ignore[arg-type]
            hypothesis_id=hypothesis_id,
            mode=mode,  # type: ignore[arg-type]
            seed=seed,
            faults=faults_meta,
            collection_started_at=started_at,
            collection_ended_at=ended_at,
            feature_version=self.config.feature_version,
            platform_config={
                "sample_interval_sec": interval,
                "samples_per_run": n_samples,
            },
            samples=samples,
        )
