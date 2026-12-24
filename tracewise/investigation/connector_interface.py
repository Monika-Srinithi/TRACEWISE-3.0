"""Abstract read-only connector interface for investigation query execution."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Tuple

from tracewise.investigation.schemas import EvidenceObservation, QueryDefinition


class ReadOnlyConnectorError(RuntimeError):
    """Raised when a read-only connector fails or times out."""


class ReadOnlyConnectorInterface(ABC):
    """Strictly read-only query execution interface."""

    @abstractmethod
    def execute_query(
        self,
        query: QueryDefinition,
        *,
        timeout_sec: float = 2.0,
    ) -> Tuple[EvidenceObservation, float]:
        """Execute a read-only query and return (EvidenceObservation, actual_latency_ms)."""
