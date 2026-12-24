"""Comprehensive Phase 5 evaluation across known, unknown, noisy, missing, and insufficient cohorts."""

from __future__ import annotations

import math
import random
import time
from collections import defaultdict
from typing import Any, Dict, List, Tuple

import numpy as np

from tracewise.abstention.abstention_gate import VerifiedDiagnosisGate
from tracewise.abstention.schemas import DecisionStatus
from tracewise.twin.config import ALL_HYPOTHESES
from tracewise.twin.evaluation import _mask_samples
from tracewise.twin.schemas import ExperimentTelemetryRecord, TelemetrySample


def _wilson_ci(successes: int, total: int, z: float = 1.96) -> Tuple[float, float]:
    if total == 0:
        return (0.0, 0.0)
    p = successes / total
    denom = 1.0 + z * z / total
    center = (p + z * z / (2.0 * total)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + z * z / (4.0 * total)) / total)) / denom
    return (round(max(0.0, center - half), 4), round(min(1.0, center + half), 4))


def _add_noise_to_samples(samples: List[TelemetrySample], noise_scale: float, rng: random.Random) -> List[TelemetrySample]:
    noisy: List[TelemetrySample] = []
    numeric_fields = (
        "producer_throughput_rps",
        "broker_pending_count",
        "consumer_latency_p99_ms",
        "validator_error_rate",
        "processor_latency_p99_ms",
    )
    for s in samples:
        d = s.model_dump()
        for f in numeric_fields:
            if d.get(f) is not None and float(d[f]) > 0:
                d[f] = max(0.0, float(d[f]) * rng.lognormvariate(0.0, noise_scale))
        noisy.append(TelemetrySample.model_validate(d))
    return noisy


def evaluate_known_cohort(
    gate: VerifiedDiagnosisGate,
    eval_records: List[ExperimentTelemetryRecord],
    *,
    alpha: float = 0.05,
) -> Dict[str, Any]:
    n = len(eval_records)
    accepted = 0
    accepted_correct = 0
    false_abstention = 0
    known_to_unknown = 0
    status_counts: Dict[str, int] = defaultdict(int)
    set_sizes: List[int] = []
    set_types: Dict[str, int] = defaultdict(int)
    marginal_cov_hits = 0
    per_class_cov: Dict[str, List[int]] = defaultdict(list)
    latencies_ms: List[float] = []

    for rec in eval_records:
        t0 = time.perf_counter()
        resp = gate.diagnose_samples(rec.samples, significance_level=alpha)
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)

        status_counts[resp.decision_status.value] += 1
        set_sizes.append(resp.prediction_set_size)
        set_types[resp.prediction_set_type] += 1

        if rec.hypothesis_id in resp.prediction_set:
            marginal_cov_hits += 1
            per_class_cov[rec.hypothesis_id].append(1)
        else:
            per_class_cov[rec.hypothesis_id].append(0)

        if resp.decision_status in (
            DecisionStatus.ACCEPTED_KNOWN_DIAGNOSIS,
            DecisionStatus.NORMAL_OPERATION,
        ):
            accepted += 1
            if resp.accepted_hypothesis == rec.hypothesis_id:
                accepted_correct += 1
        else:
            false_abstention += 1
            if resp.decision_status == DecisionStatus.UNKNOWN_OR_OUT_OF_MODEL:
                known_to_unknown += 1

    selective_risk = (accepted - accepted_correct) / accepted if accepted > 0 else 0.0
    return {
        "n": n,
        "alpha": alpha,
        "acceptance_rate": round(accepted / n, 4),
        "false_abstention_rate": round(false_abstention / n, 4),
        "known_to_unknown_false_rejection_rate": round(known_to_unknown / n, 4),
        "accepted_accuracy": round(accepted_correct / accepted, 4) if accepted > 0 else 0.0,
        "selective_risk": round(selective_risk, 4),
        "empirical_marginal_coverage": round(marginal_cov_hits / n, 4),
        "marginal_coverage_wilson_95ci": list(_wilson_ci(marginal_cov_hits, n)),
        "mean_prediction_set_size": round(float(np.mean(set_sizes)), 4),
        "empty_set_rate": round(set_types["EMPTY"] / n, 4),
        "singleton_set_rate": round(set_types["SINGLETON"] / n, 4),
        "multiple_set_rate": round(set_types["MULTIPLE"] / n, 4),
        "status_counts": dict(status_counts),
        "class_conditional_coverage": {
            h: round(float(np.mean(per_class_cov[h])), 4) for h in ALL_HYPOTHESES if per_class_cov[h]
        },
        "mean_decision_latency_ms": round(float(np.mean(latencies_ms)), 3),
    }


def evaluate_unknown_cohort(
    gate: VerifiedDiagnosisGate,
    unknown_records: List[ExperimentTelemetryRecord],
    *,
    alpha: float = 0.05,
) -> Dict[str, Any]:
    n = len(unknown_records)
    detected_unknown = 0
    abstained_any = 0
    false_accepted = 0
    by_scenario: Dict[str, Dict[str, int]] = defaultdict(lambda: defaultdict(int))

    for rec in unknown_records:
        resp = gate.diagnose_samples(rec.samples, significance_level=alpha)
        scen = rec.hypothesis_id
        by_scenario[scen]["total"] += 1
        by_scenario[scen][resp.decision_status.value] += 1

        if resp.decision_status == DecisionStatus.UNKNOWN_OR_OUT_OF_MODEL:
            detected_unknown += 1
            abstained_any += 1
        elif resp.decision_status in (
            DecisionStatus.AMBIGUOUS_DIAGNOSIS,
            DecisionStatus.INSUFFICIENT_EVIDENCE,
        ):
            abstained_any += 1
        else:
            false_accepted += 1

    return {
        "n": n,
        "alpha": alpha,
        "unknown_detection_rate_strict": round(detected_unknown / n, 4) if n else 0.0,
        "unknown_abstention_rate_total": round(abstained_any / n, 4) if n else 0.0,
        "unknown_false_acceptance_rate": round(false_accepted / n, 4) if n else 0.0,
        "unknown_false_acceptance_wilson_95ci": list(_wilson_ci(false_accepted, n)),
        "by_scenario": {k: dict(v) for k, v in sorted(by_scenario.items())},
    }


def evaluate_stress_cohorts(
    gate: VerifiedDiagnosisGate,
    eval_records: List[ExperimentTelemetryRecord],
    *,
    alpha: float = 0.05,
) -> Dict[str, Any]:
    rng = random.Random(5555)
    noisy_recs = [
        rec.model_copy(update={"samples": _add_noise_to_samples(rec.samples, 0.25, rng)})
        for rec in eval_records
    ]
    missing_recs = [
        rec.model_copy(update={"samples": _mask_samples(rec.samples, 0.20, rng)})
        for rec in eval_records
    ]
    insufficient_recs = [
        rec.model_copy(
            update={
                "samples": [
                    TelemetrySample(observation_timestamp=s.observation_timestamp) for s in rec.samples
                ]
            }
        )
        for rec in eval_records[:10]
    ]

    insuff_correct = sum(
        1
        for r in insufficient_recs
        if gate.diagnose_samples(r.samples, significance_level=alpha).decision_status
        == DecisionStatus.INSUFFICIENT_EVIDENCE
    )

    return {
        "noisy_telemetry_lognormal_0.25": evaluate_known_cohort(gate, noisy_recs, alpha=alpha),
        "missing_telemetry_20pct": evaluate_known_cohort(gate, missing_recs, alpha=alpha),
        "insufficient_evidence_10cases": {
            "n": len(insufficient_recs),
            "insufficient_detected_rate": round(insuff_correct / len(insufficient_recs), 4),
        },
    }
