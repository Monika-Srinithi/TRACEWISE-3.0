"""Isolated Ground-Truth Store for fault injection experiments.

Uses a dedicated SQLite WAL database completely separate from logistics_platform
operational and telemetry databases.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional

from logistics_platform.common.schemas import utc_now_iso


class ExperimentStatus(str, Enum):
    CREATED = "CREATED"
    VALIDATED = "VALIDATED"
    RUNNING = "RUNNING"
    STOPPING = "STOPPING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    RECOVERY_REQUIRED = "RECOVERY_REQUIRED"


VALID_TRANSITIONS: Dict[ExperimentStatus, set[ExperimentStatus]] = {
    ExperimentStatus.CREATED: {ExperimentStatus.VALIDATED, ExperimentStatus.FAILED, ExperimentStatus.CANCELLED},
    ExperimentStatus.VALIDATED: {ExperimentStatus.RUNNING, ExperimentStatus.CANCELLED, ExperimentStatus.FAILED},
    ExperimentStatus.RUNNING: {
        ExperimentStatus.STOPPING,
        ExperimentStatus.FAILED,
        ExperimentStatus.RECOVERY_REQUIRED,
    },
    ExperimentStatus.STOPPING: {
        ExperimentStatus.COMPLETED,
        ExperimentStatus.FAILED,
        ExperimentStatus.RECOVERY_REQUIRED,
    },
    ExperimentStatus.RECOVERY_REQUIRED: {
        ExperimentStatus.STOPPING,
        ExperimentStatus.COMPLETED,
        ExperimentStatus.FAILED,
    },
    ExperimentStatus.COMPLETED: set(),
    ExperimentStatus.FAILED: set(),
    ExperimentStatus.CANCELLED: set(),
}


class StateTransitionError(ValueError):
    """Raised when an invalid experiment lifecycle transition is attempted."""


class GroundTruthStore:
    """Dedicated isolated store for experiment metadata, ground-truth labels, and audit logs."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=10.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS experiments (
                    experiment_id TEXT PRIMARY KEY,
                    mode TEXT NOT NULL,
                    status TEXT NOT NULL,
                    seed INTEGER NOT NULL,
                    faults_json TEXT NOT NULL,
                    expected_impact_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    started_at TEXT,
                    ended_at TEXT,
                    recovery_status TEXT,
                    error_message TEXT,
                    software_version TEXT NOT NULL,
                    notes TEXT
                );
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS injection_records (
                    injection_id TEXT PRIMARY KEY,
                    experiment_id TEXT NOT NULL,
                    fault_id TEXT NOT NULL,
                    fault_type TEXT NOT NULL,
                    target_service TEXT NOT NULL,
                    parameters_json TEXT NOT NULL,
                    seed INTEGER NOT NULL,
                    start_time TEXT,
                    end_time TEXT,
                    status TEXT NOT NULL,
                    error_message TEXT
                );
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS audit_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    action TEXT NOT NULL,
                    experiment_id TEXT,
                    target_service TEXT,
                    details_json TEXT NOT NULL,
                    outcome TEXT NOT NULL
                );
                """
            )
            conn.commit()

    def create_experiment(
        self,
        *,
        experiment_id: str,
        mode: str,
        seed: int,
        faults: List[Dict[str, Any]],
        expected_impact: Dict[str, Any],
        software_version: str,
        notes: Optional[str] = None,
    ) -> Dict[str, Any]:
        now = utc_now_iso()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO experiments (
                    experiment_id, mode, status, seed, faults_json, expected_impact_json,
                    created_at, recovery_status, software_version, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    experiment_id,
                    mode,
                    ExperimentStatus.CREATED.value,
                    seed,
                    json.dumps(faults),
                    json.dumps(expected_impact),
                    now,
                    "NOT_STARTED",
                    software_version,
                    notes,
                ),
            )
            for f in faults:
                conn.execute(
                    """
                    INSERT INTO injection_records (
                        injection_id, experiment_id, fault_id, fault_type, target_service,
                        parameters_json, seed, status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        f"INJ_{f['fault_id']}",
                        experiment_id,
                        f["fault_id"],
                        f["fault_type"],
                        f["target_service"],
                        json.dumps(f["parameters"]),
                        seed,
                        ExperimentStatus.CREATED.value,
                    ),
                )
            conn.commit()
        return self.get_experiment(experiment_id)  # type: ignore[return-value]

    def transition_experiment(
        self,
        experiment_id: str,
        target_status: ExperimentStatus,
        *,
        started_at: Optional[str] = None,
        ended_at: Optional[str] = None,
        recovery_status: Optional[str] = None,
        error_message: Optional[str] = None,
    ) -> Dict[str, Any]:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT status FROM experiments WHERE experiment_id = ?",
                (experiment_id,),
            ).fetchone()
            if row is None:
                raise KeyError(f"Experiment {experiment_id} not found")
            current = ExperimentStatus(row["status"])
            if target_status not in VALID_TRANSITIONS[current]:
                raise StateTransitionError(
                    f"Invalid transition {current.value} -> {target_status.value} for {experiment_id}"
                )
            conn.execute(
                """
                UPDATE experiments
                SET status = ?,
                    started_at = COALESCE(?, started_at),
                    ended_at = COALESCE(?, ended_at),
                    recovery_status = COALESCE(?, recovery_status),
                    error_message = COALESCE(?, error_message)
                WHERE experiment_id = ?
                """,
                (
                    target_status.value,
                    started_at,
                    ended_at,
                    recovery_status,
                    error_message,
                    experiment_id,
                ),
            )
            conn.commit()
        return self.get_experiment(experiment_id)  # type: ignore[return-value]

    def update_injection_record(
        self,
        experiment_id: str,
        fault_id: str,
        *,
        status: str,
        start_time: Optional[str] = None,
        end_time: Optional[str] = None,
        error_message: Optional[str] = None,
    ) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                UPDATE injection_records
                SET status = ?,
                    start_time = COALESCE(?, start_time),
                    end_time = COALESCE(?, end_time),
                    error_message = COALESCE(?, error_message)
                WHERE experiment_id = ? AND fault_id = ?
                """,
                (status, start_time, end_time, error_message, experiment_id, fault_id),
            )
            conn.commit()

    def get_experiment(self, experiment_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM experiments WHERE experiment_id = ?",
                (experiment_id,),
            ).fetchone()
            if row is None:
                return None
            inj_rows = conn.execute(
                "SELECT * FROM injection_records WHERE experiment_id = ? ORDER BY fault_id ASC",
                (experiment_id,),
            ).fetchall()
        return {
            "experiment_id": row["experiment_id"],
            "mode": row["mode"],
            "status": row["status"],
            "seed": row["seed"],
            "faults": json.loads(row["faults_json"]),
            "expected_impact": json.loads(row["expected_impact_json"]),
            "created_at": row["created_at"],
            "started_at": row["started_at"],
            "ended_at": row["ended_at"],
            "recovery_status": row["recovery_status"],
            "error_message": row["error_message"],
            "software_version": row["software_version"],
            "notes": row["notes"],
            "injections": [
                {
                    "injection_id": r["injection_id"],
                    "experiment_id": r["experiment_id"],
                    "fault_id": r["fault_id"],
                    "fault_type": r["fault_type"],
                    "target_service": r["target_service"],
                    "parameters": json.loads(r["parameters_json"]),
                    "seed": r["seed"],
                    "start_time": r["start_time"],
                    "end_time": r["end_time"],
                    "status": r["status"],
                    "error_message": r["error_message"],
                }
                for r in inj_rows
            ],
        }

    def list_experiments(self, status: Optional[str] = None, limit: int = 100) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            if status:
                rows = conn.execute(
                    "SELECT experiment_id FROM experiments WHERE status = ? ORDER BY created_at DESC LIMIT ?",
                    (status, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT experiment_id FROM experiments ORDER BY created_at DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        return [self.get_experiment(r["experiment_id"]) for r in rows if self.get_experiment(r["experiment_id"])]  # type: ignore[misc]

    def record_audit(
        self,
        *,
        actor: str,
        action: str,
        outcome: str,
        experiment_id: Optional[str] = None,
        target_service: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO audit_log (timestamp, actor, action, experiment_id, target_service, details_json, outcome)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    utc_now_iso(),
                    actor,
                    action,
                    experiment_id,
                    target_service,
                    json.dumps(details or {}),
                    outcome,
                ),
            )
            conn.commit()

    def get_audit_log(self, limit: int = 100) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM audit_log ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [
            {
                "id": r["id"],
                "timestamp": r["timestamp"],
                "actor": r["actor"],
                "action": r["action"],
                "experiment_id": r["experiment_id"],
                "target_service": r["target_service"],
                "details": json.loads(r["details_json"]),
                "outcome": r["outcome"],
            }
            for r in rows
        ]
