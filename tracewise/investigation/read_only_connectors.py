"""Strictly read-only live HTTP/SQLite connectors and deterministic replay connector."""

from __future__ import annotations

import sqlite3
import time
from pathlib import Path
from typing import Dict, Optional, Tuple

import httpx

from logistics_platform.common.schemas import utc_now_iso
from tracewise.investigation.connector_interface import (
    ReadOnlyConnectorError,
    ReadOnlyConnectorInterface,
)
from tracewise.investigation.schemas import EvidenceObservation, QueryDefinition
from tracewise.twin.schemas import FeatureVector


class LiveReadOnlyConnector(ReadOnlyConnectorInterface):
    """Executes strictly GET HTTP calls and read-only SQLite SELECT queries against Phase 1."""

    def __init__(
        self,
        *,
        service_urls: Dict[str, str],
        operational_db_path: Optional[Path] = None,
    ) -> None:
        self.service_urls = {k: v.rstrip("/") for k, v in service_urls.items()}
        self.operational_db_path = operational_db_path

    def _query_sqlite_ro(self, query: QueryDefinition) -> float:
        if self.operational_db_path is None or not self.operational_db_path.exists():
            raise ReadOnlyConnectorError("Operational DB path unavailable for read-only SQL query")
        sql_upper = query.endpoint.strip().upper()
        if not sql_upper.startswith("SELECT "):
            raise ReadOnlyConnectorError(f"Rejected non-SELECT SQL query: {query.endpoint}")
        uri = f"file:{self.operational_db_path.as_posix()}?mode=ro"
        with sqlite3.connect(uri, uri=True, timeout=2.0) as conn:
            conn.execute("PRAGMA query_only = ON;")
            row = conn.execute(query.endpoint).fetchone()
        return float(row[0]) if row and row[0] is not None else 0.0

    def execute_query(
        self,
        query: QueryDefinition,
        *,
        timeout_sec: float = 2.0,
    ) -> Tuple[EvidenceObservation, float]:
        t0 = time.perf_counter()
        if query.method == "SQL_RO":
            val = self._query_sqlite_ro(query)
            lat_ms = round((time.perf_counter() - t0) * 1000.0, 3)
            now = utc_now_iso()
            return (
                EvidenceObservation(
                    query_id=query.query_id,
                    source_id=f"sqlite_ro://{query.target_service}",
                    observation_timestamp=now,
                    window_start=now,
                    window_end=now,
                    metric_name=query.metric_name,
                    target_feature_name=query.target_feature_name,
                    value=val,
                    overlap_group=query.overlap_group,
                ),
                lat_ms,
            )

        if query.method != "GET":
            raise ReadOnlyConnectorError(f"Disallowed HTTP method {query.method!r}")

        base = self.service_urls.get(query.target_service)
        if not base:
            raise ReadOnlyConnectorError(f"No URL configured for service {query.target_service!r}")

        try:
            resp = httpx.get(f"{base}{query.endpoint}", timeout=timeout_sec)
            resp.raise_for_status()
            data = resp.json()
        except Exception as exc:
            raise ReadOnlyConnectorError(f"GET {base}{query.endpoint} failed: {exc}") from exc

        lat_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        val: Optional[float] = None
        if query.query_id == "Q_PRODUCER_RATE":
            val = float(data.get("throughput_rps", 0.0))
        elif query.query_id == "Q_BROKER_QUEUE":
            val = float(data.get("pending_count", 0.0))
        elif query.query_id == "Q_BROKER_DLQ":
            val = float(data.get("dead_letter_count", 0.0))
        elif query.query_id == "Q_CONSUMER_LAT":
            val = float(data.get("latency_p99_ms", 0.0))
        elif query.query_id == "Q_VALIDATOR_ERR":
            val = float(data.get("error_rate", 0.0))
        elif query.query_id == "Q_PROCESSOR_LAT":
            val = float(data.get("latency_p99_ms", 0.0))
        elif query.query_id == "Q_TELEMETRY_HEALTH":
            svcs = data.get("services", {})
            val = float(sum(1 for v in svcs.values() if v.get("status") != "UP"))

        now = utc_now_iso()
        return (
            EvidenceObservation(
                query_id=query.query_id,
                source_id=f"{base}{query.endpoint}",
                observation_timestamp=now,
                window_start=now,
                window_end=now,
                metric_name=query.metric_name,
                target_feature_name=query.target_feature_name,
                value=val,
                overlap_group=query.overlap_group,
            ),
            lat_ms,
        )


class ReplayReadOnlyConnector(ReadOnlyConnectorInterface):
    """Deterministic read-only connector replaying held-out evaluation FeatureVectors."""

    def __init__(self, full_feature_vector: FeatureVector) -> None:
        self.full_fv = full_feature_vector

    def execute_query(
        self,
        query: QueryDefinition,
        *,
        timeout_sec: float = 2.0,
    ) -> Tuple[EvidenceObservation, float]:
        val = self.full_fv.values.get(query.target_feature_name)
        now = self.full_fv.window_end or utc_now_iso()
        return (
            EvidenceObservation(
                query_id=query.query_id,
                source_id=f"replay://{query.target_service}/{query.endpoint}",
                observation_timestamp=now,
                window_start=self.full_fv.window_start,
                window_end=self.full_fv.window_end,
                metric_name=query.metric_name,
                target_feature_name=query.target_feature_name,
                value=float(val) if val is not None else None,
                overlap_group=query.overlap_group,
            ),
            query.expected_latency_ms,
        )
