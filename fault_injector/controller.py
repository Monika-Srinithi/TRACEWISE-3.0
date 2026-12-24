"""FaultController: manages experiment lifecycle, safe injection, rollback, and recovery."""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Dict, List, Optional
from uuid import uuid4

import httpx

from fault_injector.catalogue import FAULT_CATALOGUE, CreateExperimentRequest
from fault_injector.ground_truth import (
    ExperimentStatus,
    GroundTruthStore,
    StateTransitionError,
)
from logistics_platform.common.schemas import utc_now_iso


class TargetConflictError(RuntimeError):
    """Raised when a running experiment already holds a fault on the same target service."""


class FaultInjectionError(RuntimeError):
    """Raised when applying or clearing a fault on a target service fails."""


class FaultController:
    """Coordinates deterministic fault injection and isolated ground-truth recording."""

    def __init__(
        self,
        store: GroundTruthStore,
        service_urls: Dict[str, str],
        controller_token: str,
        software_version: str = "1.0.0",
    ) -> None:
        self.store = store
        self.service_urls = {k: v.rstrip("/") for k, v in service_urls.items()}
        self.controller_token = controller_token
        self.software_version = software_version

    def _headers(self) -> Dict[str, str]:
        return {"x-fault-controller-token": self.controller_token}

    def create_experiment(self, req: CreateExperimentRequest, actor: str = "api") -> Dict[str, Any]:
        exp_id = req.experiment_id or f"EXP_{uuid4().hex[:10].upper()}"
        faults_data: List[Dict[str, Any]] = []
        expected_impact: Dict[str, str] = {}

        for spec in req.faults:
            defn = FAULT_CATALOGUE[spec.fault_type]
            faults_data.append(
                {
                    "fault_id": spec.fault_id,
                    "fault_type": spec.fault_type,
                    "target_service": defn.target_service,
                    "parameters": spec.parameters,
                }
            )
            expected_impact.update(defn.expected_impact)

        self.store.create_experiment(
            experiment_id=exp_id,
            mode=req.mode,
            seed=req.seed,
            faults=faults_data,
            expected_impact=expected_impact,
            software_version=self.software_version,
            notes=req.notes,
        )
        validated = self.store.transition_experiment(exp_id, ExperimentStatus.VALIDATED)
        self.store.record_audit(
            actor=actor,
            action="CREATE_EXPERIMENT",
            outcome="SUCCESS",
            experiment_id=exp_id,
            details={"mode": req.mode, "seed": req.seed, "faults": faults_data},
        )
        return validated

    def _active_targets(self, exclude_exp_id: Optional[str] = None) -> Dict[str, str]:
        active: Dict[str, str] = {}
        for status in (ExperimentStatus.RUNNING.value, ExperimentStatus.RECOVERY_REQUIRED.value):
            for exp in self.store.list_experiments(status=status):
                if exp["experiment_id"] == exclude_exp_id:
                    continue
                for f in exp["faults"]:
                    active[f["target_service"]] = exp["experiment_id"]
        return active

    def _merge_target_params(self, faults: List[Dict[str, Any]], seed: int) -> Dict[str, Dict[str, Any]]:
        merged: Dict[str, Dict[str, Any]] = defaultdict(lambda: {"seed": seed})
        for f in faults:
            target = f["target_service"]
            for k, v in f["parameters"].items():
                merged[target][k] = v
        return dict(merged)

    def start_experiment(self, experiment_id: str, actor: str = "api") -> Dict[str, Any]:
        exp = self.store.get_experiment(experiment_id)
        if exp is None:
            raise KeyError(f"Experiment {experiment_id} not found")

        if exp["status"] != ExperimentStatus.VALIDATED.value:
            raise StateTransitionError(
                f"Cannot start experiment {experiment_id} in state {exp['status']}"
            )

        needed_targets = {f["target_service"] for f in exp["faults"]}
        active_targets = self._active_targets(exclude_exp_id=experiment_id)
        conflicts = needed_targets.intersection(active_targets.keys())
        if conflicts:
            conflict_desc = {t: active_targets[t] for t in sorted(conflicts)}
            self.store.record_audit(
                actor=actor,
                action="START_EXPERIMENT",
                outcome="REJECTED_CONFLICT",
                experiment_id=experiment_id,
                details={"conflicts": conflict_desc},
            )
            raise TargetConflictError(f"Target service conflict: {conflict_desc}")

        target_payloads = self._merge_target_params(exp["faults"], exp["seed"])
        applied_targets: List[str] = []
        now = utc_now_iso()

        try:
            with httpx.Client(timeout=3.0) as client:
                for target, payload in target_payloads.items():
                    base = self.service_urls.get(target)
                    if not base:
                        raise FaultInjectionError(f"No URL configured for target service {target!r}")
                    resp = client.post(
                        f"{base}/_control/fault",
                        json=payload,
                        headers=self._headers(),
                    )
                    resp.raise_for_status()
                    applied_targets.append(target)
        except Exception as exc:
            # Roll back any targets that already received the fault
            rollback_ok = True
            with httpx.Client(timeout=3.0) as client:
                for target in applied_targets:
                    try:
                        client.delete(
                            f"{self.service_urls[target]}/_control/fault",
                            headers=self._headers(),
                        ).raise_for_status()
                    except Exception:
                        rollback_ok = False

            for f in exp["faults"]:
                self.store.update_injection_record(
                    experiment_id,
                    f["fault_id"],
                    status=ExperimentStatus.FAILED.value,
                    error_message=str(exc),
                )

            fail_status = ExperimentStatus.FAILED if rollback_ok else ExperimentStatus.RECOVERY_REQUIRED
            self.store.transition_experiment(
                experiment_id,
                fail_status,
                ended_at=utc_now_iso(),
                recovery_status="ROLLED_BACK" if rollback_ok else "ROLLBACK_FAILED",
                error_message=str(exc),
            )
            self.store.record_audit(
                actor=actor,
                action="START_EXPERIMENT",
                outcome="FAILED",
                experiment_id=experiment_id,
                details={"error": str(exc), "rollback_ok": rollback_ok},
            )
            raise FaultInjectionError(f"Failed to start experiment {experiment_id}: {exc}") from exc

        for f in exp["faults"]:
            self.store.update_injection_record(
                experiment_id,
                f["fault_id"],
                status=ExperimentStatus.RUNNING.value,
                start_time=now,
            )

        updated = self.store.transition_experiment(
            experiment_id,
            ExperimentStatus.RUNNING,
            started_at=now,
            recovery_status="ACTIVE",
        )
        self.store.record_audit(
            actor=actor,
            action="START_EXPERIMENT",
            outcome="SUCCESS",
            experiment_id=experiment_id,
            details={"applied_targets": applied_targets},
        )
        return updated

    def stop_experiment(self, experiment_id: str, actor: str = "api") -> Dict[str, Any]:
        exp = self.store.get_experiment(experiment_id)
        if exp is None:
            raise KeyError(f"Experiment {experiment_id} not found")

        if exp["status"] in (ExperimentStatus.COMPLETED.value, ExperimentStatus.CANCELLED.value):
            return exp

        if exp["status"] == ExperimentStatus.VALIDATED.value:
            cancelled = self.store.transition_experiment(
                experiment_id,
                ExperimentStatus.CANCELLED,
                ended_at=utc_now_iso(),
                recovery_status="NOT_APPLIED",
            )
            self.store.record_audit(
                actor=actor,
                action="CANCEL_EXPERIMENT",
                outcome="SUCCESS",
                experiment_id=experiment_id,
            )
            return cancelled

        self.store.transition_experiment(experiment_id, ExperimentStatus.STOPPING)

        targets = sorted({f["target_service"] for f in exp["faults"]})
        failed_targets: Dict[str, str] = {}
        now = utc_now_iso()

        with httpx.Client(timeout=3.0) as client:
            for target in targets:
                base = self.service_urls.get(target)
                try:
                    if not base:
                        raise FaultInjectionError(f"No URL for {target}")
                    resp = client.delete(f"{base}/_control/fault", headers=self._headers())
                    resp.raise_for_status()
                except Exception as exc:
                    failed_targets[target] = str(exc)

        for f in exp["faults"]:
            tgt = f["target_service"]
            if tgt in failed_targets:
                self.store.update_injection_record(
                    experiment_id,
                    f["fault_id"],
                    status=ExperimentStatus.RECOVERY_REQUIRED.value,
                    end_time=now,
                    error_message=failed_targets[tgt],
                )
            else:
                self.store.update_injection_record(
                    experiment_id,
                    f["fault_id"],
                    status=ExperimentStatus.COMPLETED.value,
                    end_time=now,
                )

        if failed_targets:
            updated = self.store.transition_experiment(
                experiment_id,
                ExperimentStatus.RECOVERY_REQUIRED,
                ended_at=now,
                recovery_status="PARTIAL_FAILURE",
                error_message=f"Failed to clear targets: {failed_targets}",
            )
            self.store.record_audit(
                actor=actor,
                action="STOP_EXPERIMENT",
                outcome="RECOVERY_REQUIRED",
                experiment_id=experiment_id,
                details={"failed_targets": failed_targets},
            )
            return updated

        updated = self.store.transition_experiment(
            experiment_id,
            ExperimentStatus.COMPLETED,
            ended_at=now,
            recovery_status="RECOVERED",
        )
        self.store.record_audit(
            actor=actor,
            action="STOP_EXPERIMENT",
            outcome="SUCCESS",
            experiment_id=experiment_id,
            details={"cleared_targets": targets},
        )
        return updated

    def recover_interrupted(self, actor: str = "recovery") -> List[Dict[str, Any]]:
        results: List[Dict[str, Any]] = []
        for status in (ExperimentStatus.RUNNING.value, ExperimentStatus.RECOVERY_REQUIRED.value):
            for exp in self.store.list_experiments(status=status):
                results.append(self.stop_experiment(exp["experiment_id"], actor=actor))
        return results
