"""Reproducible feature extraction from live platform telemetry sequences.

Preserves missingness (None) without fabricating values and computes both
continuous temporal/cross-metric features and canonical categorical labels.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

import numpy as np

from tracewise.twin.config import (
    LABEL_DOWN_RATIO,
    LABEL_STOPPED_RATIO,
    LABEL_UP_RATIO,
)
from tracewise.twin.schemas import FeatureVector, TelemetrySample

CORE_SIGNALS: Tuple[str, ...] = (
    "producer_throughput_rps",
    "broker_pending_count",
    "consumer_latency_p99_ms",
    "consumer_throughput_rps",
    "validator_error_rate",
    "processor_latency_p99_ms",
    "processor_throughput_rps",
    "unhealthy_service_count",
)

CANONICAL_LABEL_SIGNALS: Tuple[str, ...] = (
    "producer_gen_rate",
    "broker_pending_mean",
    "consumer_latency_p99_max",
    "consumer_throughput_mean",
    "validator_invalid_rate",
    "processor_latency_p99_max",
    "processor_throughput_mean",
)


def _valid_vals(samples: List[TelemetrySample], attr: str) -> List[float]:
    out: List[float] = []
    for s in samples:
        v = getattr(s, attr, None)
        if v is not None and not np.isnan(float(v)):
            out.append(float(v))
    return out


def _slope(vals: List[float]) -> Optional[float]:
    if len(vals) < 2:
        return None
    x = np.arange(len(vals), dtype=float)
    y = np.asarray(vals, dtype=float)
    x_c = x - x.mean()
    denom = float(np.dot(x_c, x_c))
    if denom == 0.0:
        return 0.0
    return float(np.dot(x_c, y - y.mean()) / denom)


def _counter_rate(samples: List[TelemetrySample], attr: str, interval_sec: float = 0.4) -> Optional[float]:
    vals = _valid_vals(samples, attr)
    if len(vals) < 2:
        return None
    dt = max((len(vals) - 1) * interval_sec, 0.1)
    return float(max(0.0, vals[-1] - vals[0]) / dt)


def categorize_ratio(value: Optional[float], baseline_median: Optional[float]) -> str:
    """Assign TRACEWISE 3.0 categorical label relative to normal baseline median."""
    if value is None or baseline_median is None:
        return "Missing"
    denom = max(float(baseline_median), 1e-6)
    ratio = float(value) / denom
    if ratio < LABEL_STOPPED_RATIO:
        return "Stopped"
    if ratio < LABEL_DOWN_RATIO:
        return "Down"
    if ratio > LABEL_UP_RATIO:
        return "Up"
    return "Flat"


class FeatureExtractor:
    """Deterministic feature extractor with missingness preservation."""

    def __init__(self, feature_version: str = "twin-feat-v1.0", sample_interval_sec: float = 0.4) -> None:
        self.feature_version = feature_version
        self.sample_interval_sec = sample_interval_sec

    def extract(
        self,
        samples: List[TelemetrySample],
        *,
        normal_medians: Optional[Dict[str, float]] = None,
    ) -> FeatureVector:
        if not samples:
            return FeatureVector(
                feature_version=self.feature_version,
                sample_count=0,
                values={},
                categorical_labels={},
                missing_features=[],
                coverage=0.0,
            )

        feats: Dict[str, Optional[float]] = {}

        # 1. Instantaneous counter-derived rates (high sensitivity over short windows)
        feats["producer_gen_rate"] = _counter_rate(samples, "producer_generated_count", self.sample_interval_sec)
        feats["validator_invalid_rate"] = _counter_rate(samples, "validator_invalid_count", self.sample_interval_sec)
        feats["broker_dead_letter_rate"] = _counter_rate(samples, "broker_dead_letter_count", self.sample_interval_sec)

        # 2. Temporal summary statistics per core signal
        for sig in CORE_SIGNALS:
            vals = _valid_vals(samples, sig)
            if not vals:
                feats[f"{sig}__mean"] = None
                feats[f"{sig}__std"] = None
                feats[f"{sig}__max"] = None
                feats[f"{sig}__slope"] = None
            else:
                arr = np.asarray(vals, dtype=float)
                feats[f"{sig}__mean"] = float(np.mean(arr))
                feats[f"{sig}__std"] = float(np.std(arr))
                feats[f"{sig}__max"] = float(np.max(arr))
                feats[f"{sig}__slope"] = _slope(vals)

        # 3. Canonical aliases used for categorical labelling
        feats["broker_pending_mean"] = feats.get("broker_pending_count__mean")
        feats["consumer_latency_p99_max"] = feats.get("consumer_latency_p99_ms__max")
        feats["consumer_throughput_mean"] = feats.get("consumer_throughput_rps__mean")
        feats["processor_latency_p99_max"] = feats.get("processor_latency_p99_ms__max")
        feats["processor_throughput_mean"] = feats.get("processor_throughput_rps__mean")

        # 4. Cross-metric relationships
        pending = feats.get("broker_pending_mean")
        cons_rps = feats.get("consumer_throughput_mean")
        if pending is not None and cons_rps is not None:
            feats["backlog_to_throughput_ratio"] = float(pending / max(cons_rps, 0.05))
        else:
            feats["backlog_to_throughput_ratio"] = None

        proc_lat = feats.get("processor_latency_p99_max")
        cons_lat = feats.get("consumer_latency_p99_max")
        if proc_lat is not None and cons_lat is not None:
            feats["processor_to_consumer_latency_ratio"] = float(proc_lat / max(cons_lat, 1.0))
        else:
            feats["processor_to_consumer_latency_ratio"] = None

        # 5. Signal missingness
        missing_feats = [k for k, v in feats.items() if v is None]
        total_feats = len(feats)
        coverage = float((total_feats - len(missing_feats)) / total_feats) if total_feats else 0.0
        feats["missing_signal_fraction"] = float(1.0 - coverage)

        # 6. Categorical labels relative to normal baseline medians (if provided)
        cat_labels: Dict[str, str] = {}
        if normal_medians is not None:
            for sig_name in CANONICAL_LABEL_SIGNALS:
                cat_labels[sig_name] = categorize_ratio(feats.get(sig_name), normal_medians.get(sig_name))

        return FeatureVector(
            feature_version=self.feature_version,
            window_start=samples[0].observation_timestamp,
            window_end=samples[-1].observation_timestamp,
            sample_count=len(samples),
            values=feats,
            categorical_labels=cat_labels,
            missing_features=missing_feats,
            coverage=round(coverage, 4),
        )
