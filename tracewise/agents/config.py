"""Configuration for the TRACEWISE 3.0 Agentic Orchestration Service."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict

from logistics_platform.common.fault_hooks import DEFAULT_CONTROLLER_TOKEN


@dataclass(frozen=True)
class AgentOrchestratorConfig:
    orchestrator_version: str = "agents-v1.0"
    ollama_url: str = "http://127.0.0.1:11434"
    default_model: str = "qwen2.5:3b"
    fallback_model: str = "llama3.2:3b"
    ollama_timeout_sec: float = 45.0
    db_path: Path = field(
        default_factory=lambda: Path("data/local_runtime/agent_workflows.db")
    )
    controller_token: str = DEFAULT_CONTROLLER_TOKEN
    service_urls: Dict[str, str] = field(
        default_factory=lambda: {
            "telemetry": "http://127.0.0.1:8006",
            "broker": "http://127.0.0.1:8002",
            "fault_controller": "http://127.0.0.1:8007",
            "diagnosis": "http://127.0.0.1:8014",
            "abstention": "http://127.0.0.1:8015",
            "investigation": "http://127.0.0.1:8016",
            "evidence": "http://127.0.0.1:8017",
            "counterfactual": "http://127.0.0.1:8018",
            "remediation": "http://127.0.0.1:8020",
        }
    )


DEFAULT_AGENT_CONFIG = AgentOrchestratorConfig()
