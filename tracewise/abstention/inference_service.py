"""Read-only FastAPI service for Phase 5 Verified Diagnosis & Abstention."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException

from logistics_platform.common.schemas import HealthResponse
from tracewise.abstention.abstention_gate import VerifiedDiagnosisGate
from tracewise.abstention.calibration import load_calibration_artifact
from tracewise.abstention.config import AbstentionConfig
from tracewise.abstention.schemas import VerifiedDiagnosisRequest, VerifiedDiagnosisResponse
from tracewise.twin.fingerprint_model import TwinFingerprintModel


def create_app(
    *,
    model_path: Optional[Path] = None,
    calibration_path: Optional[Path] = None,
    config: Optional[AbstentionConfig] = None,
) -> FastAPI:
    cfg = config or AbstentionConfig()
    mpath = model_path or cfg.model_path
    cpath = calibration_path or cfg.calibration_path

    model = TwinFingerprintModel.load(mpath)
    cal = load_calibration_artifact(cpath)
    gate = VerifiedDiagnosisGate(model=model, calibration=cal, config=cfg, model_path=mpath)

    app = FastAPI(title="TRACEWISE Verified Diagnosis & Abstention Service", version=cfg.abstention_version)
    app.state.gate = gate

    @app.get("/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        return HealthResponse(
            service="abstention_gate",
            status="healthy",
            version=cfg.abstention_version,
            details={
                "model_version": model.model_version,
                "calibration_version": cal.manifest.calibration_version,
            },
        )

    @app.get("/abstention/model-info")
    def model_info() -> Dict[str, Any]:
        return {
            "abstention_version": cfg.abstention_version,
            "model_version": model.model_version,
            "feature_version": model.feature_version,
            "significance_level_default": cfg.significance_level,
            "posterior_accept_threshold": cfg.posterior_accept_threshold,
            "min_observation_coverage": cfg.min_observation_coverage,
        }

    @app.get("/abstention/calibration-info")
    def calibration_info() -> Dict[str, Any]:
        return cal.manifest.model_dump()

    @app.post("/diagnose/verified", response_model=VerifiedDiagnosisResponse)
    def diagnose_verified(req: VerifiedDiagnosisRequest) -> VerifiedDiagnosisResponse:
        try:
            if req.samples is not None:
                return gate.diagnose_samples(
                    req.samples,
                    prior_scheme=req.prior_scheme,
                    custom_priors=req.custom_priors,
                    significance_level=req.significance_level,
                )
            if req.feature_vector is not None:
                return gate.diagnose_feature_vector(
                    req.feature_vector,
                    prior_scheme=req.prior_scheme,
                    custom_priors=req.custom_priors,
                    significance_level=req.significance_level,
                )
            raise HTTPException(status_code=422, detail="Either 'samples' or 'feature_vector' must be provided")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/diagnose/verified/batch", response_model=List[VerifiedDiagnosisResponse])
    def diagnose_verified_batch(reqs: List[VerifiedDiagnosisRequest]) -> List[VerifiedDiagnosisResponse]:
        return [diagnose_verified(r) for r in reqs]

    return app
