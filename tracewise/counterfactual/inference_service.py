"""FastAPI service and router for Phase 8 Counterfactual Fix Rehearsal."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from tracewise.counterfactual.config import CounterfactualConfig, DEFAULT_CONFIG
from tracewise.counterfactual.intervention_catalogue import INTERVENTION_CATALOGUE
from tracewise.counterfactual.rehearsal_controller import RehearsalController
from tracewise.counterfactual.schemas import (
    CounterfactualResult,
    InterventionDefinition,
    RehearsalReport,
    RehearsalRequest,
)


class PlanRequest(BaseModel):
    diagnosed_hypothesis: str
    include_negative_control: bool = False


class BatchRehearsalRequest(BaseModel):
    requests: List[RehearsalRequest]


class CounterfactualService:
    """Thread-safe wrapper around RehearsalController."""

    def __init__(self, config: CounterfactualConfig = DEFAULT_CONFIG) -> None:
        self.controller = RehearsalController(config=config)

    def create_app(self) -> FastAPI:
        app = FastAPI(
            title="TRACEWISE 3.0 Counterfactual Fix Rehearsal Service",
            version=self.controller.config.simulation_version,
        )

        @app.get("/counterfactual/health")
        def health() -> Dict[str, Any]:
            return {
                "status": "ok",
                "service": "counterfactual_rehearsal",
                "simulation_version": self.controller.config.simulation_version,
                "isolated_from_live_platform": True,
            }

        @app.get("/counterfactual/status")
        def status() -> Dict[str, Any]:
            return {
                "simulation_version": self.controller.config.simulation_version,
                "total_experiments": len(self.controller.reports),
                "approved_count": sum(
                    1 for r in self.controller.reports.values() if r.decision.value == "REHEARSAL_APPROVED"
                ),
                "isolated_twin_only": True,
            }

        @app.get("/counterfactual/model-info")
        def model_info() -> Dict[str, Any]:
            m = self.controller.runtime.model
            return {
                "model_version": getattr(m, "model_version", "v2"),
                "n_hypotheses": len(m.fingerprints),
                "features": list(m.feature_names),
                "simulation_version": self.controller.config.simulation_version,
            }

        @app.get("/counterfactual/interventions", response_model=List[InterventionDefinition])
        def list_interventions() -> List[InterventionDefinition]:
            return INTERVENTION_CATALOGUE

        @app.post("/counterfactual/plan", response_model=List[InterventionDefinition])
        def plan_interventions(req: PlanRequest) -> List[InterventionDefinition]:
            return self.controller.plan_interventions(
                diagnosed_hypothesis=req.diagnosed_hypothesis,
                include_negative_control=req.include_negative_control,
            )

        @app.post("/counterfactual/rehearse", response_model=RehearsalReport)
        def rehearse(req: RehearsalRequest) -> RehearsalReport:
            return self.controller.rehearse(req)

        @app.post("/counterfactual/rehearse/batch", response_model=List[RehearsalReport])
        def rehearse_batch(req: BatchRehearsalRequest) -> List[RehearsalReport]:
            return [self.controller.rehearse(item) for item in req.requests]

        @app.get("/counterfactual/result/{experiment_id}", response_model=CounterfactualResult)
        def get_result(experiment_id: str) -> CounterfactualResult:
            res = self.controller.results.get(experiment_id)
            if res is None:
                raise HTTPException(status_code=404, detail=f"Experiment result {experiment_id} not found")
            return res

        @app.get("/counterfactual/report/{experiment_id}", response_model=RehearsalReport)
        def get_report(experiment_id: str) -> RehearsalReport:
            rep = self.controller.reports.get(experiment_id)
            if rep is None:
                raise HTTPException(status_code=404, detail=f"Rehearsal report {experiment_id} not found")
            return rep

        return app


def create_counterfactual_app(config: Optional[CounterfactualConfig] = None) -> FastAPI:
    """Create a standalone FastAPI application for Phase 8 counterfactual rehearsal."""
    return CounterfactualService(config=config or DEFAULT_CONFIG).create_app()
