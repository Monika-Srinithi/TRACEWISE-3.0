"""SQLite persistence for multi-agent workflow runs and history."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import List, Optional

from tracewise.agents.schemas import WorkflowRun


class WorkflowHistoryStore:
    """Stores full WorkflowRun JSON snapshots in SQLite."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS agent_workflows (
                    workflow_id TEXT PRIMARY KEY,
                    experiment_id TEXT NOT NULL,
                    data_source TEXT NOT NULL,
                    status TEXT NOT NULL,
                    model_name TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    completed_at TEXT,
                    payload_json TEXT NOT NULL
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_wf_created ON agent_workflows (created_at DESC)"
            )

    def save_run(self, run: WorkflowRun) -> None:
        payload = run.model_dump_json()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO agent_workflows (
                    workflow_id, experiment_id, data_source, status, model_name,
                    created_at, updated_at, completed_at, payload_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(workflow_id) DO UPDATE SET
                    status=excluded.status,
                    updated_at=excluded.updated_at,
                    completed_at=excluded.completed_at,
                    payload_json=excluded.payload_json
                """,
                (
                    run.workflow_id,
                    run.experiment_id,
                    run.data_source,
                    run.status.value,
                    run.model_name,
                    run.created_at,
                    run.updated_at,
                    run.completed_at,
                    payload,
                ),
            )

    def get_run(self, workflow_id: str) -> Optional[WorkflowRun]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT payload_json FROM agent_workflows WHERE workflow_id = ?",
                (workflow_id,),
            ).fetchone()
        if not row:
            return None
        return WorkflowRun.model_validate_json(row["payload_json"])

    def list_runs(self, limit: int = 25) -> List[WorkflowRun]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT payload_json FROM agent_workflows ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [WorkflowRun.model_validate_json(r["payload_json"]) for r in rows]
