"""Configuration for Phase 5 Conformal-Style Abstention & Unknown-Fault Gate."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal


@dataclass(frozen=True)
class AbstentionConfig:
    abstention_version: str = "conformal-gate-v1.0"
    model_path: Path = field(
        default_factory=lambda: Path("artifacts/twin_v2/twin_fingerprint_model_v2.json")
    )
    calibration_path: Path = field(
        default_factory=lambda: Path("artifacts/abstention/conformal_calibration.json")
    )
    significance_level: float = 0.05
    nonconformity_method: Literal["mahalanobis_norm", "neg_log_likelihood_per_dim"] = "mahalanobis_norm"
    posterior_accept_threshold: float = 0.80
    min_observation_coverage: float = 0.30
    sample_interval_sec: float = 0.3
