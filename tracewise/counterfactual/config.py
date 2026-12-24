"""Configuration for the Phase 8 Isolated Counterfactual Fix Rehearsal Engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class CounterfactualConfig:
    simulation_version: str = "cf-sim-v1.0"
    model_path: Path = field(
        default_factory=lambda: Path("artifacts/twin_v2/twin_fingerprint_model_v2.json")
    )
    n_repetitions: int = 10
    min_repetitions: int = 3
    default_seed: int = 80_000
    max_latency_regression_ms: float = 50.0
    max_error_rate_increase: float = 0.03
    max_backlog_regression: float = 3.0
    max_throughput_drop_rps: float = 0.50
    max_unhealthy_service_increase: float = 0.25
    min_target_improvement_effect_size: float = 0.25
    require_verified_manifest: bool = True
    canonical_version: str = "canon-v1.0"


DEFAULT_CONFIG = CounterfactualConfig()
