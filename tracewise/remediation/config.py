"""Configuration for the Phase 9 Remediation Recommendation & Approval Service."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class RemediationConfig:
    service_version: str = "remediation-pkg-v1.0"
    db_path: Path = field(
        default_factory=lambda: Path("data/local_runtime/approval_packages.db")
    )
    # Hard safety constant: Phase 9 never executes remediation against live services.
    execution_enabled: bool = False
    default_port: int = 8020


DEFAULT_REMEDIATION_CONFIG = RemediationConfig()
