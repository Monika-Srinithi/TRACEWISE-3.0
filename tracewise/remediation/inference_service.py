"""Dedicated FastAPI service for Phase 9 Remediation Recommendation & Human Approval Gate (port 8020).

Safety invariant: This service is strictly non-executing. It has zero live operational
write clients and never modifies logistics services, shipment data, or fault states.
"""

from __future__ import annotations

import hmac
from typing import Any, Dict, List, Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response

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

    LOOPBACK_HOSTS = {"127.0.0.1", "::1", "localhost", "testclient"}
    auth_mode = "TOKEN_REQUIRED" if cfg.api_token else "LOCALHOST_DEMO_SELF_DECLARED"

    def require_mutation_access(
        request: Request,
        response: Response,
        x_remediation_token: Optional[str] = Header(default=None),
    ) -> None:
        response.headers["X-Tracewise-Auth-Mode"] = auth_mode
        if cfg.api_token:
            if not x_remediation_token or not hmac.compare_digest(x_remediation_token, cfg.api_token):
                raise HTTPException(
                    status_code=401,
                    detail="Unauthorized: valid X-Remediation-Token header required",
                )
            return
        client_host = request.client.host if request.client else ""
        if client_host not in LOOPBACK_HOSTS:
            raise HTTPException(
                status_code=403,
                detail=(
                    "Forbidden: unauthenticated Phase 9 mutations are restricted to loopback hosts. "
                    "Set TW_REMEDIATION_API_TOKEN to enable remote authenticated access."
                ),
            )

    @app.get("/remediation/health")
    def health() -> Dict[str, Any]:
        return {
            "status": "healthy",
            "service": "remediation_approval_gate",
            "version": cfg.service_version,
            "execution_enabled": False,
            "execution_status_invariant": "NOT_EXECUTED",
            "auth_mode": auth_mode,
        }

    @app.get("/remediation/catalogue-mapping", response_model=CatalogueMappingResponse)
    def catalogue_mapping() -> Dict[str, Any]:
        return get_catalogue_mapping_snapshot()

    @app.post(
        "/remediation/packages/generate",
        response_model=ApprovalPackage,
        dependencies=[Depends(require_mutation_access)],
    )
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

    @app.post(
        "/remediation/packages/{package_id}/decision",
        response_model=ApprovalPackage,
        dependencies=[Depends(require_mutation_access)],
    )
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

    @app.post(
        "/remediation/packages/{package_id}/modify",
        response_model=ApprovalPackage,
        dependencies=[Depends(require_mutation_access)],
    )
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
