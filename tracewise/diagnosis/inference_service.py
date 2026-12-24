"""Read-only FastAPI inference service for Phase 4 Bayesian Differential Diagnosis."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException

from logistics_platform.common.schemas import HealthResponse
from tracewise.diagnosis.bayesian_engine import BayesianDiagnosisEngine
from tracewise.diagnosis.config import DiagnosisConfig
from tracewise.diagnosis.schemas import DiagnosisRequest, DiagnosisResponse
from tracewise.twin.config import ALL_HYPOTHESES
from tracewise.twin.fingerprint_model import TwinFingerprintModel


def create_app(
    *,
    model_path: Optional[Path] = None,
    config: Optional[DiagnosisConfig] = None,
) -> FastAPI:
    cfg = config or DiagnosisConfig()
    mpath = model_path or cfg.model_path
    model = TwinFingerprintModel.load(mpath)
    engine = BayesianDiagnosisEngine(model, config=cfg)

    app = FastAPI(title="TRACEWISE Bayesian Diagnosis Service", version=cfg.engine_version)
    app.state.engine = engine
    app.state.model = model

    @app.get("/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        return HealthResponse(
            service="bayesian_diagnosis",
            status="healthy",
            version=cfg.engine_version,
            details={"model_version": model.model_version, "hypotheses": len(ALL_HYPOTHESES)},
        )

    @app.get("/diagnose/model-info")
    def model_info() -> Dict[str, Any]:
        return {
            "engine_version": cfg.engine_version,
            "model_version": model.model_version,
            "feature_version": model.feature_version,
            "feature_names": model.feature_names,
            "hypotheses": list(ALL_HYPOTHESES),
            "min_observation_coverage": cfg.min_observation_coverage,
            "temporal_window_size": cfg.temporal_window_size,
        }

    @app.post("/diagnose", response_model=DiagnosisResponse)
    def diagnose(req: DiagnosisRequest) -> DiagnosisResponse:
        try:
            if req.samples is not None:
                return engine.diagnose_samples(
                    req.samples,
                    prior_scheme=req.prior_scheme,
                    custom_priors=req.custom_priors,
                    window_size=req.window_size,
                )
            if req.feature_vector is not None:
                return engine.diagnose_feature_vector(
                    req.feature_vector,
                    prior_scheme=req.prior_scheme,
                    custom_priors=req.custom_priors,
                )
            raise HTTPException(status_code=422, detail="Either 'samples' or 'feature_vector' must be provided")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/diagnose/batch", response_model=List[DiagnosisResponse])
    def diagnose_batch(reqs: List[DiagnosisRequest]) -> List[DiagnosisResponse]:
        return [diagnose(r) for r in reqs]

    return app
