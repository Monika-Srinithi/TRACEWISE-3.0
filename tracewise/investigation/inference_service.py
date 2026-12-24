"""Read-only FastAPI service for Phase 6 Investigation Planning & Execution."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from logistics_platform.common.schemas import HealthResponse
from tracewise.abstention.abstention_gate import VerifiedDiagnosisGate
from tracewise.abstention.calibration import load_calibration_artifact
from tracewise.investigation.config import InvestigationConfig
from tracewise.investigation.connector_interface import (
    ReadOnlyConnectorError,
    ReadOnlyConnectorInterface,
)
from tracewise.investigation.investigation_controller import (
    InvestigationController,
    _initial_overlap_groups,
)
from tracewise.investigation.investigation_planner import InvestigationPlanner
from tracewise.investigation.query_catalogue import QUERY_BY_ID, QUERY_CATALOGUE
from tracewise.investigation.read_only_connectors import LiveReadOnlyConnector
from tracewise.investigation.schemas import (
    EvidenceObservation,
    InvestigationPlanRequest,
    InvestigationResult,
    InvestigationRunRequest,
    QueryRankItem,
)
from tracewise.twin.fingerprint_model import TwinFingerprintModel


class ExecuteQueryRequest(BaseModel):
    query_id: str


def create_app(
    *,
    service_urls: Optional[Dict[str, str]] = None,
    operational_db_path: Optional[Path] = None,
    connector: Optional[ReadOnlyConnectorInterface] = None,
    config: Optional[InvestigationConfig] = None,
) -> FastAPI:
    cfg = config or InvestigationConfig()
    model = TwinFingerprintModel.load(cfg.model_path)
    cal = load_calibration_artifact(cfg.calibration_path)
    gate = VerifiedDiagnosisGate(model=model, calibration=cal, model_path=cfg.model_path)
    planner = InvestigationPlanner(model, config=cfg)

    urls = service_urls or {
        "producer": "http://127.0.0.1:8001",
        "broker": "http://127.0.0.1:8002",
        "consumer": "http://127.0.0.1:8003",
        "schema_validator": "http://127.0.0.1:8004",
        "processor": "http://127.0.0.1:8005",
        "telemetry": "http://127.0.0.1:8006",
    }
    active_conn: ReadOnlyConnectorInterface = connector or LiveReadOnlyConnector(
        service_urls=urls, operational_db_path=operational_db_path
    )
    controller = InvestigationController(gate=gate, planner=planner, connector=active_conn, config=cfg)

    app = FastAPI(title="TRACEWISE Investigation Planner Service", version=cfg.planner_version)
    app.state.last_result = None

    @app.get("/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        return HealthResponse(
            service="investigation_planner",
            status="healthy",
            version=cfg.planner_version,
            details={"catalogue_queries": len(QUERY_CATALOGUE), "model_version": model.model_version},
        )

    @app.get("/investigation/model-info")
    def model_info() -> Dict[str, Any]:
        return {
            "planner_version": cfg.planner_version,
            "model_version": model.model_version,
            "calibration_version": cal.manifest.calibration_version,
            "max_steps": cfg.max_steps,
            "total_cost_budget": cfg.total_cost_budget,
            "min_eig_threshold": cfg.min_eig_threshold,
        }

    @app.get("/investigation/query-catalogue")
    def query_catalogue() -> List[Dict[str, Any]]:
        return [q.model_dump() for q in QUERY_CATALOGUE]

    @app.get("/investigation/status")
    def status() -> Dict[str, Any]:
        if app.state.last_result is None:
            return {"status": "IDLE", "last_result": None}
        return {"status": "COMPLETED", "last_result": app.state.last_result.model_dump()}

    @app.post("/investigation/plan", response_model=List[QueryRankItem])
    def plan(req: InvestigationPlanRequest) -> List[QueryRankItem]:
        alpha = req.significance_level if req.significance_level is not None else cfg.significance_level
        resp = gate.diagnose_feature_vector(req.feature_vector, significance_level=alpha)
        post_map = {p.hypothesis_id: p.posterior_probability for p in resp.bayesian_posteriors}
        if not post_map:
            from tracewise.diagnosis.priors import build_priors
            post_map = build_priors("uniform")
        budget = req.remaining_budget if req.remaining_budget is not None else cfg.total_cost_budget
        return planner.plan_next(
            posteriors=post_map,
            executed_query_ids=set(req.executed_query_ids),
            observed_overlap_groups=_initial_overlap_groups(req.feature_vector),
            remaining_budget=budget,
            selection_policy=req.selection_policy,
        )

    @app.post("/investigation/execute", response_model=EvidenceObservation)
    def execute(req: ExecuteQueryRequest) -> EvidenceObservation:
        q = QUERY_BY_ID.get(req.query_id)
        if q is None:
            raise HTTPException(status_code=404, detail=f"Unknown query_id: {req.query_id!r}")
        try:
            obs, _ = active_conn.execute_query(q, timeout_sec=cfg.max_query_latency_ms / 1000.0)
            return obs
        except ReadOnlyConnectorError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.post("/investigation/run", response_model=InvestigationResult)
    def run(req: InvestigationRunRequest) -> InvestigationResult:
        res = controller.run_investigation(
            req.initial_feature_vector,
            selection_policy=req.selection_policy,
            max_steps=req.max_steps,
            total_cost_budget=req.total_cost_budget,
            significance_level=req.significance_level,
            seed=req.seed,
        )
        app.state.last_result = res
        return res

    return app
