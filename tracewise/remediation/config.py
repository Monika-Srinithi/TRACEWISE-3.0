"""Configuration for the Phase 9 Remediation Recommendation & Approval Service."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


@dataclass(frozen=True)
class RemediationConfig:
    service_version: str = "remediation-pkg-v1.0"
    db_path: Path = field(
        default_factory=lambda: Path("data/local_runtime/approval_packages.db")
    )
    # Hard safety constant: Phase 9 never executes remediation against live services.
    execution_enabled: bool = False
    default_port: int = 8020
    # Optional bearer/header token for reviewer auth on mutating endpoints.
    # When unset, mutating routes strictly require loopback client hosts and report
    # auth_mode="LOCALHOST_DEMO_SELF_DECLARED".
    api_token: Optional[str] = field(
        default_factory=lambda: os.getenv("TW_REMEDIATION_API_TOKEN") or None
    )


DEFAULT_REMEDIATION_CONFIG = RemediationConfig()
