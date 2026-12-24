"""Configuration for the Phase 6 Information-Gain Investigation Planner."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class InvestigationConfig:
    planner_version: str = "ig-planner-v1.0"
    model_path: Path = field(
        default_factory=lambda: Path("artifacts/twin_v2/twin_fingerprint_model_v2.json")
    )
    calibration_path: Path = field(
        default_factory=lambda: Path("artifacts/abstention/conformal_calibration.json")
    )
    max_steps: int = 5
    total_cost_budget: float = 8.0
    max_query_latency_ms: float = 2000.0
    min_eig_threshold: float = 0.002
    latency_cost_weight: float = 0.25
    significance_level: float = 0.05
    posterior_accept_threshold: float = 0.80
    max_observation_age_sec: float = 60.0
    sample_interval_sec: float = 0.3
