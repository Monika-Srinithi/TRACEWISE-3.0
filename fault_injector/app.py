"""FastAPI Fault Injection Controller service (isolated from operational telemetry)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import Depends, FastAPI, Header, HTTPException

from fault_injector.catalogue import FAULT_CATALOGUE, CreateExperimentRequest
from fault_injector.controller import (
    FaultController,
    FaultInjectionError,
    TargetConflictError,
)
from fault_injector.ground_truth import GroundTruthStore, StateTransitionError
from logistics_platform.common.config import PlatformConfig
from logistics_platform.common.fault_hooks import DEFAULT_CONTROLLER_TOKEN
from logistics_platform.common.schemas import HealthResponse


def create_app(
    *,
    gt_db_path: Optional[Path] = None,
    service_urls: Optional[Dict[str, str]] = None,
    controller_token: Optional[str] = None,
) -> FastAPI:
    cfg = PlatformConfig.from_env()
    db_path = gt_db_path or Path(os.getenv("TW_GROUND_TRUTH_DB", "data/fault_injector/ground_truth.db"))
    token = controller_token or os.getenv("TW_FAULT_CONTROLLER_TOKEN", DEFAULT_CONTROLLER_TOKEN)
    urls = service_urls or {
        "producer": cfg.producer_url,
        "broker": cfg.broker_url,
        "consumer": cfg.consumer_url,
        "schema_validator": cfg.validator_url,
        "processor": cfg.processor_url,
    }

    store = GroundTruthStore(db_path)
    controller = FaultController(
        store=store,
        service_urls=urls,
        controller_token=token,
        software_version=cfg.deployment_version,
    )

    def require_token(x_fault_controller_token: Optional[str] = Header(default=None)) -> None:
        if x_fault_controller_token != token:
            raise HTTPException(status_code=403, detail="Unauthorized: invalid fault controller token")

    app = FastAPI(title="TRACEWISE Fault Injection Controller", version=cfg.deployment_version)
    app.state.store = store
    app.state.controller = controller

    @app.get("/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        return HealthResponse(
            service="fault_injector",
            status="healthy",
            version=cfg.deployment_version,
            details={"catalogue_size": len(FAULT_CATALOGUE)},
        )

    @app.get("/fault-catalogue")
    def fault_catalogue() -> Dict[str, Any]:
        return {"faults": {k: v.to_dict() for k, v in FAULT_CATALOGUE.items()}}

    @app.post("/experiments", dependencies=[Depends(require_token)])
    def create_experiment(req: CreateExperimentRequest) -> Dict[str, Any]:
        try:
            return controller.create_experiment(req)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/experiments/{experiment_id}/start", dependencies=[Depends(require_token)])
    def start_experiment(experiment_id: str) -> Dict[str, Any]:
        try:
            return controller.start_experiment(experiment_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except TargetConflictError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except StateTransitionError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except FaultInjectionError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.post("/experiments/{experiment_id}/stop", dependencies=[Depends(require_token)])
    def stop_experiment(experiment_id: str) -> Dict[str, Any]:
        try:
            return controller.stop_experiment(experiment_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except StateTransitionError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.post("/experiments/recover", dependencies=[Depends(require_token)])
    def recover_interrupted() -> List[Dict[str, Any]]:
        return controller.recover_interrupted()

    @app.get("/experiments", dependencies=[Depends(require_token)])
    def list_experiments(status: Optional[str] = None, limit: int = 100) -> List[Dict[str, Any]]:
        return store.list_experiments(status=status, limit=limit)

    @app.get("/experiments/{experiment_id}", dependencies=[Depends(require_token)])
    def get_experiment(experiment_id: str) -> Dict[str, Any]:
        exp = store.get_experiment(experiment_id)
        if exp is None:
            raise HTTPException(status_code=404, detail=f"Experiment {experiment_id} not found")
        return exp

    @app.get("/audit-log", dependencies=[Depends(require_token)])
    def audit_log(limit: int = 100) -> List[Dict[str, Any]]:
        return store.get_audit_log(limit=limit)

    return app


app = create_app()
