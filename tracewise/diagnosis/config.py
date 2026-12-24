"""Configuration for the Phase 4 Bayesian Differential Diagnosis Engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class DiagnosisConfig:
    engine_version: str = "bayes-diag-v1.0"
    model_path: Path = field(
        default_factory=lambda: Path("artifacts/twin_v2/twin_fingerprint_model_v2.json")
    )
    sample_interval_sec: float = 0.3
    temporal_window_size: int = 3
    min_observation_coverage: float = 0.30
    log_likelihood_floor: float = -1e6
    posterior_concentration_threshold: float = 0.80
