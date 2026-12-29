"""SQLite WAL persistence with immutable append-only human approval audit log."""

from __future__ import annotations

import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from tracewise.remediation.assurance_passport import compute_passport_hash
from tracewise.remediation.schemas import (
    ApprovalAuditEntry,
    ApprovalPackage,
    ApprovalStatus,
    HumanApproverRecord,
    HumanDecisionAction,
    HumanDecisionRequest,
    ModifyPackageRequest,
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ApprovalPackageStore:
    """Stores ApprovalPackage snapshots and immutable append-only audit records in SQLite."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS approval_packages (
                    package_id TEXT PRIMARY KEY,
                    experiment_id TEXT NOT NULL,
                    workflow_id TEXT,
                    approval_status TEXT NOT NULL,
                    execution_status TEXT NOT NULL CHECK (execution_status = 'NOT_EXECUTED'),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_pkg_created ON approval_packages (created_at DESC)"
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS approval_audit_log (
                    audit_id TEXT PRIMARY KEY,
                    package_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    actor_role TEXT,
                    previous_status TEXT,
                    new_status TEXT NOT NULL,
                    rationale TEXT,
                    execution_status TEXT NOT NULL CHECK (execution_status = 'NOT_EXECUTED'),
                    timestamp TEXT NOT NULL
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_audit_pkg ON approval_audit_log (package_id, timestamp ASC)"
            )
            # Enforce immutability of audit records at the SQLite engine level.
            conn.execute(
                """
                CREATE TRIGGER IF NOT EXISTS trg_audit_no_update
                BEFORE UPDATE ON approval_audit_log
                BEGIN
                    SELECT RAISE(ABORT, 'approval_audit_log is immutable and cannot be updated');
                END;
                """
            )
            conn.execute(
                """
                CREATE TRIGGER IF NOT EXISTS trg_audit_no_delete
                BEFORE DELETE ON approval_audit_log
                BEGIN
                    SELECT RAISE(ABORT, 'approval_audit_log is immutable and cannot be deleted');
                END;
                """
            )

    def save_new_package(self, pkg: ApprovalPackage) -> ApprovalPackage:
        if pkg.execution_status != "NOT_EXECUTED":
            raise ValueError("Execution status must remain NOT_EXECUTED.")
        audit = ApprovalAuditEntry(
            audit_id=f"AUD_{uuid.uuid4().hex[:10].upper()}",
            package_id=pkg.package_id,
            event_type="PACKAGE_CREATED",
            actor="tracewise_remediation_service",
            actor_role="deterministic_gate",
            previous_status=None,
            new_status=pkg.approval_status.value,
            rationale="; ".join(pkg.eligibility_reasons) if pkg.eligibility_reasons else pkg.incident_summary,
            execution_status="NOT_EXECUTED",
            timestamp=pkg.created_at,
        )
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO approval_packages (
                    package_id, experiment_id, workflow_id, approval_status,
                    execution_status, created_at, updated_at, payload_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    pkg.package_id,
                    pkg.experiment_id,
                    pkg.workflow_id,
                    pkg.approval_status.value,
                    "NOT_EXECUTED",
                    pkg.created_at,
                    pkg.updated_at,
                    pkg.model_dump_json(),
                ),
            )
            self._insert_audit(conn, audit)
        return pkg

    def modify_package(
        self,
        package_id: str,
        req: ModifyPackageRequest,
    ) -> ApprovalPackage:
        """Apply technical edits, recompute passport SHA-256, and invalidate any prior approval."""
        pkg = self.get_package(package_id)
        if pkg is None:
            raise KeyError(f"Approval package {package_id} not found.")

        old_hash = pkg.passport_hash or compute_passport_hash(pkg)
        prev_status = pkg.approval_status.value
        had_prior_review = pkg.human_approver is not None or pkg.bound_passport_hash is not None

        for field_name in (
            "risks",
            "validation_procedure",
            "acceptance_criteria",
            "monitoring_requirements",
            "rollback_triggers",
            "rollback_procedure",
        ):
            val = getattr(req, field_name)
            if val is not None:
                setattr(pkg, field_name, list(val))

        new_hash = compute_passport_hash(pkg)
        now = _utc_now()
        pkg.passport_hash = new_hash
        pkg.updated_at = now
        pkg.execution_status = "NOT_EXECUTED"

        hash_changed = new_hash != old_hash
        event_type = "PACKAGE_MODIFIED"
        if hash_changed and had_prior_review:
            pkg.approval_invalidated = True
            pkg.human_approver = None
            pkg.approval_status = ApprovalStatus.PENDING_HUMAN_APPROVAL
            event_type = "APPROVAL_INVALIDATED_PACKAGE_MODIFIED"

        audit = ApprovalAuditEntry(
            audit_id=f"AUD_{uuid.uuid4().hex[:10].upper()}",
            package_id=pkg.package_id,
            event_type=event_type,
            actor=req.actor.strip(),
            actor_role="Package Editor",
            previous_status=prev_status,
            new_status=pkg.approval_status.value,
            rationale=f"{req.reason.strip()} [hash {old_hash[:12]}... -> {new_hash[:12]}...]",
            execution_status="NOT_EXECUTED",
            timestamp=now,
        )
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE approval_packages
                SET approval_status = ?, execution_status = 'NOT_EXECUTED',
                    updated_at = ?, payload_json = ?
                WHERE package_id = ?
                """,
                (pkg.approval_status.value, now, pkg.model_dump_json(), pkg.package_id),
            )
            self._insert_audit(conn, audit)
        return pkg

    def _insert_audit(self, conn: sqlite3.Connection, entry: ApprovalAuditEntry) -> None:
        conn.execute(
            """
            INSERT INTO approval_audit_log (
                audit_id, package_id, event_type, actor, actor_role,
                previous_status, new_status, rationale, execution_status, timestamp
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                entry.audit_id,
                entry.package_id,
                entry.event_type,
                entry.actor,
                entry.actor_role,
                entry.previous_status,
                entry.new_status,
                entry.rationale,
                "NOT_EXECUTED",
                entry.timestamp,
            ),
        )

    def get_package(self, package_id: str) -> Optional[ApprovalPackage]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT payload_json FROM approval_packages WHERE package_id = ?",
                (package_id,),
            ).fetchone()
        if not row:
            return None
        return ApprovalPackage.model_validate_json(row["payload_json"])

    def list_packages(self, limit: int = 50) -> List[ApprovalPackage]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT payload_json FROM approval_packages ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [ApprovalPackage.model_validate_json(r["payload_json"]) for r in rows]

    def list_audit_entries(self, package_id: str) -> List[ApprovalAuditEntry]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT audit_id, package_id, event_type, actor, actor_role,
                       previous_status, new_status, rationale, execution_status, timestamp
                FROM approval_audit_log
                WHERE package_id = ?
                ORDER BY timestamp ASC, rowid ASC
                """,
                (package_id,),
            ).fetchall()
        return [ApprovalAuditEntry(**dict(r)) for r in rows]

    def record_human_decision(
        self,
        package_id: str,
        req: HumanDecisionRequest,
    ) -> ApprovalPackage:
        """Record APPROVE / REJECT / REQUEST_MODIFICATIONS while keeping NOT_EXECUTED permanently."""
        pkg = self.get_package(package_id)
        if pkg is None:
            raise KeyError(f"Approval package {package_id} not found.")

        if pkg.approval_status in (
            ApprovalStatus.BLOCKED_INELIGIBLE,
            ApprovalStatus.INCOMPLETE_PACKAGE,
        ) and req.decision == HumanDecisionAction.APPROVE:
            raise ValueError(
                f"Cannot approve package {package_id} with status {pkg.approval_status.value}. "
                "Blocked or incomplete packages cannot receive actionable approval."
            )

        if pkg.approval_status not in (
            ApprovalStatus.PENDING_HUMAN_APPROVAL,
            ApprovalStatus.MODIFICATIONS_REQUESTED,
            ApprovalStatus.BLOCKED_INELIGIBLE,
            ApprovalStatus.INCOMPLETE_PACKAGE,
        ):
            raise ValueError(
                f"Package {package_id} already has terminal review status {pkg.approval_status.value}."
            )

        prev_status = pkg.approval_status.value
        current_hash = compute_passport_hash(pkg)
        if pkg.passport_hash is None:
            pkg.passport_hash = current_hash
        elif pkg.passport_hash != current_hash:
            raise RuntimeError(
                f"Passport hash mismatch on {package_id}: stored={pkg.passport_hash[:12]}... "
                f"!= recomputed={current_hash[:12]}... (tampered package cannot be reviewed)."
            )
        if req.expected_passport_hash and req.expected_passport_hash != current_hash:
            raise RuntimeError(
                f"Stale passport hash: expected={req.expected_passport_hash[:12]}... "
                f"!= current={current_hash[:12]}... (package changed; refresh review)."
            )

        now = _utc_now()
        status_map = {
            HumanDecisionAction.APPROVE: ApprovalStatus.APPROVED_NOT_EXECUTED,
            HumanDecisionAction.REJECT: ApprovalStatus.REJECTED,
            HumanDecisionAction.REQUEST_MODIFICATIONS: ApprovalStatus.MODIFICATIONS_REQUESTED,
        }
        new_status = status_map[req.decision]

        pkg.human_approver = HumanApproverRecord(
            approver_id=req.approver_id.strip(),
            approver_role=(req.approver_role or "Human Operator").strip(),
            decision=req.decision,
            rationale=req.rationale.strip() if req.rationale else None,
            decided_at=now,
        )
        pkg.bound_passport_hash = current_hash
        pkg.approval_invalidated = False
        pkg.approval_status = new_status
        pkg.execution_status = "NOT_EXECUTED"
        pkg.updated_at = now

        audit = ApprovalAuditEntry(
            audit_id=f"AUD_{uuid.uuid4().hex[:10].upper()}",
            package_id=pkg.package_id,
            event_type=f"HUMAN_DECISION_{req.decision.value}",
            actor=pkg.human_approver.approver_id,
            actor_role=pkg.human_approver.approver_role,
            previous_status=prev_status,
            new_status=new_status.value,
            rationale=pkg.human_approver.rationale,
            execution_status="NOT_EXECUTED",
            timestamp=now,
        )
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE approval_packages
                SET approval_status = ?, execution_status = 'NOT_EXECUTED',
                    updated_at = ?, payload_json = ?
                WHERE package_id = ?
                """,
                (new_status.value, now, pkg.model_dump_json(), pkg.package_id),
            )
            self._insert_audit(conn, audit)
        return pkg

    def modify_package(
        self,
        package_id: str,
        req: ModifyPackageRequest,
    ) -> ApprovalPackage:
        """Apply technical edits, recompute passport SHA-256, and invalidate any prior approval."""
        pkg = self.get_package(package_id)
        if pkg is None:
            raise KeyError(f"Approval package {package_id} not found.")

        old_hash = pkg.passport_hash or compute_passport_hash(pkg)
        prev_status = pkg.approval_status.value
        had_prior_review = pkg.human_approver is not None or pkg.bound_passport_hash is not None

        for field_name in (
            "risks",
            "validation_procedure",
            "acceptance_criteria",
            "monitoring_requirements",
            "rollback_triggers",
            "rollback_procedure",
        ):
            val = getattr(req, field_name)
            if val is not None:
                setattr(pkg, field_name, list(val))

        new_hash = compute_passport_hash(pkg)
        now = _utc_now()
        pkg.passport_hash = new_hash
        pkg.updated_at = now
        pkg.execution_status = "NOT_EXECUTED"

        hash_changed = new_hash != old_hash
        event_type = "PACKAGE_MODIFIED"
        if hash_changed and had_prior_review:
            pkg.approval_invalidated = True
            pkg.human_approver = None
            pkg.approval_status = ApprovalStatus.PENDING_HUMAN_APPROVAL
            event_type = "APPROVAL_INVALIDATED_PACKAGE_MODIFIED"

        audit = ApprovalAuditEntry(
            audit_id=f"AUD_{uuid.uuid4().hex[:10].upper()}",
            package_id=pkg.package_id,
            event_type=event_type,
            actor=req.actor.strip(),
            actor_role="Package Editor",
            previous_status=prev_status,
            new_status=pkg.approval_status.value,
            rationale=f"{req.reason.strip()} [hash {old_hash[:12]}... -> {new_hash[:12]}...]",
            execution_status="NOT_EXECUTED",
            timestamp=now,
        )
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE approval_packages
                SET approval_status = ?, execution_status = 'NOT_EXECUTED',
                    updated_at = ?, payload_json = ?
                WHERE package_id = ?
                """,
                (pkg.approval_status.value, now, pkg.model_dump_json(), pkg.package_id),
            )
            self._insert_audit(conn, audit)
        return pkg
