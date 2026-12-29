"""Dedicated FastAPI service for Phase 9 Remediation Recommendation & Human Approval Gate (port 8020).

Safety invariant: This service is strictly non-executing. It has zero live operational
write clients and never modifies logistics services, shipment data, or fault states.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException

from tracewise.remediation.assurance_passport import (
    PassportVerificationResult,
    verify_passport_integrity,
)
from tracewise.remediation.catalogue_mapper import get_catalogue_mapping_snapshot
from tracewise.remediation.config import DEFAULT_REMEDIATION_CONFIG, RemediationConfig
from tracewise.remediation.package_builder import build_approval_package
from tracewise.remediation.persistence import ApprovalPackageStore
from tracewise.remediation.rollback_simulator import (
    RollbackReadinessReport,
    evaluate_rollback_readiness,
)
from tracewise.remediation.schemas import (
    ApprovalAuditEntry,
    ApprovalPackage,
    CatalogueMappingResponse,
    GeneratePackageRequest,
    HumanDecisionRequest,
    ModifyPackageRequest,
    RollbackSimRequest,
    TournamentRequest,
)
from tracewise.remediation.tournament import TournamentResult, run_remediation_tournament


def create_app(config: Optional[RemediationConfig] = None) -> FastAPI:
    cfg = config or DEFAULT_REMEDIATION_CONFIG
    store = ApprovalPackageStore(cfg.db_path)

    app = FastAPI(
        title="TRACEWISE 3.0 Phase 9 Remediation Recommendation & Human Approval Service",
        version=cfg.service_version,
    )
    app.state.config = cfg
    app.state.store = store

    @app.get("/remediation/health")
    def health() -> Dict[str, Any]:
        return {
            "status": "healthy",
            "service": "remediation_approval_gate",
            "version": cfg.service_version,
            "execution_enabled": False,
            "execution_status_invariant": "NOT_EXECUTED",
        }

    @app.get("/remediation/catalogue-mapping", response_model=CatalogueMappingResponse)
    def catalogue_mapping() -> Dict[str, Any]:
        return get_catalogue_mapping_snapshot()

    @app.post("/remediation/packages/generate", response_model=ApprovalPackage)
    def generate_package(req: GeneratePackageRequest) -> ApprovalPackage:
        pkg = build_approval_package(req)
        return store.save_new_package(pkg)

    @app.get("/remediation/packages", response_model=List[ApprovalPackage])
    def list_packages(limit: int = 50) -> List[ApprovalPackage]:
        return store.list_packages(limit=limit)

    @app.get("/remediation/packages/{package_id}", response_model=ApprovalPackage)
    def get_package(package_id: str) -> ApprovalPackage:
        pkg = store.get_package(package_id)
        if pkg is None:
            raise HTTPException(status_code=404, detail=f"Approval package {package_id} not found")
        return pkg

    @app.get("/remediation/packages/{package_id}/audit", response_model=List[ApprovalAuditEntry])
    def get_package_audit(package_id: str) -> List[ApprovalAuditEntry]:
        if store.get_package(package_id) is None:
            raise HTTPException(status_code=404, detail=f"Approval package {package_id} not found")
        return store.list_audit_entries(package_id)

    @app.post("/remediation/packages/{package_id}/decision", response_model=ApprovalPackage)
    def submit_human_decision(package_id: str, req: HumanDecisionRequest) -> ApprovalPackage:
        try:
            return store.record_human_decision(package_id, req)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.get("/remediation/packages/{package_id}/verify-passport", response_model=PassportVerificationResult)
    def verify_package_passport(package_id: str) -> PassportVerificationResult:
        pkg = store.get_package(package_id)
        if pkg is None:
            raise HTTPException(status_code=404, detail=f"Approval package {package_id} not found")
        return verify_passport_integrity(pkg)

    @app.post("/remediation/packages/{package_id}/modify", response_model=ApprovalPackage)
    def modify_package(package_id: str, req: ModifyPackageRequest) -> ApprovalPackage:
        try:
            return store.modify_package(package_id, req)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/remediation/tournament/run", response_model=TournamentResult)
    def run_tournament(req: TournamentRequest) -> TournamentResult:
        return run_remediation_tournament(
            scenario_hypothesis=req.scenario_hypothesis,
            diagnosis_status=req.diagnosis_status,
            evidence_gate_decision=req.evidence_gate_decision,
            manifest_verified=req.manifest_verified,
            seed=req.seed,
            n_repetitions=req.n_repetitions,
        )

    @app.post("/remediation/rollback/simulate", response_model=RollbackReadinessReport)
    def simulate_rollback(req: RollbackSimRequest) -> RollbackReadinessReport:
        return evaluate_rollback_readiness(
            scenario_hypothesis=req.scenario_hypothesis,
            intervention_id=req.intervention_id,
            parameters=req.parameters,
            seed=req.seed,
            n_repetitions=req.n_repetitions,
            residual_spike_ms=req.residual_spike_ms,
        )

    return app
