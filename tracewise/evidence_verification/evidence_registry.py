"""Isolated SQLite WAL registry for evidence records, commitments, manifests, and reports."""

from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

from logistics_platform.common.schemas import utc_now_iso
from tracewise.evidence_verification.schemas import (
    EvidenceManifest,
    EvidenceRecord,
    VerificationReport,
)


class DuplicateCommitmentError(ValueError):
    """Raised when attempting to overwrite an immutable committed evidence record or manifest."""


class EvidenceRegistry:
    """Dedicated isolated persistence for Phase 7 commitments and verification history."""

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
                CREATE TABLE IF NOT EXISTS committed_evidence (
                    investigation_id TEXT NOT NULL,
                    evidence_id TEXT NOT NULL,
                    record_json TEXT NOT NULL,
                    evidence_hash TEXT NOT NULL,
                    commitment_hash TEXT NOT NULL,
                    committed_at TEXT NOT NULL,
                    PRIMARY KEY (investigation_id, evidence_id)
                );
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS manifests (
                    investigation_id TEXT PRIMARY KEY,
                    manifest_json TEXT NOT NULL,
                    manifest_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS verification_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    investigation_id TEXT NOT NULL,
                    gate_decision TEXT NOT NULL,
                    report_json TEXT NOT NULL,
                    verified_at TEXT NOT NULL
                );
                """
            )
            conn.commit()

    def save_manifest_and_records(
        self,
        *,
        records: List[EvidenceRecord],
        manifest: EvidenceManifest,
    ) -> None:
        inv_id = manifest.investigation_id
        comm_by_id = {c.evidence_id: c for c in manifest.commitments}
        with self._lock, self._connect() as conn:
            existing_m = conn.execute(
                "SELECT manifest_hash FROM manifests WHERE investigation_id = ?",
                (inv_id,),
            ).fetchone()
            if existing_m is not None:
                raise DuplicateCommitmentError(
                    f"Immutable manifest already exists for investigation {inv_id}"
                )
            for rec in records:
                comm = comm_by_id[rec.evidence_id]
                conn.execute(
                    """
                    INSERT INTO committed_evidence (
                        investigation_id, evidence_id, record_json, evidence_hash, commitment_hash, committed_at
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        inv_id,
                        rec.evidence_id,
                        rec.model_dump_json(),
                        comm.evidence_hash,
                        comm.commitment_hash,
                        comm.commitment_timestamp,
                    ),
                )
            conn.execute(
                """
                INSERT INTO manifests (investigation_id, manifest_json, manifest_hash, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (inv_id, manifest.model_dump_json(), manifest.manifest_hash, manifest.created_at),
            )
            conn.commit()

    def get_manifest(self, investigation_id: str) -> Optional[EvidenceManifest]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT manifest_json FROM manifests WHERE investigation_id = ?",
                (investigation_id,),
            ).fetchone()
        if row is None:
            return None
        return EvidenceManifest.model_validate_json(row["manifest_json"])

    def get_records(self, investigation_id: str) -> List[EvidenceRecord]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT record_json FROM committed_evidence WHERE investigation_id = ? ORDER BY rowid ASC",
                (investigation_id,),
            ).fetchall()
        return [EvidenceRecord.model_validate_json(r["record_json"]) for r in rows]

    def record_verification(self, report: VerificationReport) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO verification_history (investigation_id, gate_decision, report_json, verified_at)
                VALUES (?, ?, ?, ?)
                """,
                (
                    report.investigation_id,
                    report.gate_decision.value,
                    report.model_dump_json(),
                    report.verified_at,
                ),
            )
            conn.commit()

    def get_history(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT investigation_id, gate_decision, verified_at FROM verification_history ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [
            {
                "investigation_id": r["investigation_id"],
                "gate_decision": r["gate_decision"],
                "verified_at": r["verified_at"],
            }
            for r in rows
        ]
