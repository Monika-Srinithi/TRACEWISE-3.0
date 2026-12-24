"""Configuration for Phase 7 Evidence Verification, Necessity, and Commitments."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class VerificationConfig:
    verifier_version: str = "evd-gate-v1.0"
    hash_algorithm: str = "sha256"
    canonical_version: str = "canon-v1.0"
    commitment_version: str = "commit-v1.0"
    model_path: Path = field(
        default_factory=lambda: Path("artifacts/twin_v2/twin_fingerprint_model_v2.json")
    )
    calibration_path: Path = field(
        default_factory=lambda: Path("artifacts/abstention/conformal_calibration.json")
    )
    registry_db_path: Path = field(
        default_factory=lambda: Path("data/evidence_verification/evidence_registry.db")
    )
    necessity_prob_delta_threshold: float = 0.05
    necessity_tvd_threshold: float = 0.05
    contributing_tvd_threshold: float = 0.01
    contradictory_prob_delta_threshold: float = -0.02
    posterior_accept_threshold: float = 0.80
    max_timestamp_skew_sec: float = 86400.0
    min_verified_records: int = 1
