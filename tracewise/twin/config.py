"""Configuration, hypothesis registry, and split seed ranges for the Twin Engine."""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Tuple

SINGLE_FAULTS: Tuple[str, ...] = (
    "producer_slowdown",
    "broker_backlog",
    "consumer_slowdown",
    "schema_corruption",
    "processor_slowdown",
)

PAIR_FAULTS: Tuple[Tuple[str, str], ...] = tuple(itertools.combinations(SINGLE_FAULTS, 2))


def pair_hypothesis_id(f1: str, f2: str) -> str:
    a, b = sorted((f1, f2))
    return f"PAIR::{a}+{b}"


ALL_FAULT_HYPOTHESES: Tuple[str, ...] = SINGLE_FAULTS + tuple(
    pair_hypothesis_id(a, b) for a, b in PAIR_FAULTS
)
ALL_HYPOTHESES: Tuple[str, ...] = ("NORMAL",) + ALL_FAULT_HYPOTHESES

# Original TRACEWISE 3.0 categorical thresholds relative to normal baseline median
LABEL_STOPPED_RATIO = 0.02
LABEL_DOWN_RATIO = 0.70
LABEL_UP_RATIO = 1.40

# Disjoint random seed ranges per dataset split to prevent leakage
SPLIT_SEED_RANGES: Dict[str, Tuple[int, int]] = {
    "train": (10_000, 19_999),
    "calibration": (20_000, 29_999),
    "evaluation": (30_000, 39_999),
}


@dataclass(frozen=True)
class TwinConfig:
    feature_version: str = "twin-feat-v1.0"
    model_version: str = "twin-fp-v1.0"
    sample_interval_sec: float = 0.4
    samples_per_run: int = 4
    recovery_settle_sec: float = 0.5
    cov_shrinkage: float = 0.70
    artifacts_dir: Path = field(default_factory=lambda: Path("artifacts/twin"))
    datasets_dir: Path = field(default_factory=lambda: Path("data/twin/datasets"))
