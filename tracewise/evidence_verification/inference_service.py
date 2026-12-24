"""Read-only FastAPI router for Phase 7 Evidence Verification, Commitments & Necessity."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from logistics_platform.common.schemas import HealthResponse
from tracewise.evidence_verification.config import VerificationConfig
from tracewise.evidence_verification.evidence_registry import (
    DuplicateCommitmentError,
    EvidenceRegistry,
)
from tracewise.evidence_verification.integrity_verifier import verify_integrity
from tracewise.evidence_verification.necessity_analyzer import analyze_necessity
from tracewise.evidence_verification.schemas import (
    EvidenceIntegrityResult,
    EvidenceManifest,
    EvidenceNecessityResult,
    EvidenceRecord,
    EvidenceVerificationRequest,
    VerificationReport,
)
from tracewise.evidence_verification.verification_controller import VerificationController
from tracewise.twin.fingerprint_model import TwinFingerprintModel
from tracewise.twin.schemas import FeatureVector


class CommitRequest(BaseModel):
    investigation_id: str
    evidence_records: List[EvidenceRecord]


class VerifyCommitmentRequest(BaseModel):
    evidence_records: List[EvidenceRecord]
    manifest: EvidenceManifest


class NecessityRequest(BaseModel):
    evidence_records: List[EvidenceRecord]
    feature_vector: FeatureVector


def create_app(
    *,
    model_path: Optional[Path] = None,
    registry_db_path: Optional[Path] = None,
    config: Optional[VerificationConfig] = None,
) -> FastAPI:
    cfg = config or VerificationConfig()
    mpath = model_path or cfg.model_path
    rpath = registry_db_path or cfg.registry_db_path

    model = TwinFingerprintModel.load(mpath)
    registry = EvidenceRegistry(rpath)
    controller = VerificationController(model=model, registry=registry, config=cfg)

    app = FastAPI(title="TRACEWISE Evidence Verification Service", version=cfg.verifier_version)
    app.state.controller = controller
    app.state.registry = registry

    @app.get("/evidence/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        return HealthResponse(
            service="evidence_verification",
            status="healthy",
            version=cfg.verifier_version,
            details={"hash_algorithm": cfg.hash_algorithm, "canonical_version": cfg.canonical_version},
        )

    @app.get("/evidence/model-info")
    def model_info() -> Dict[str, Any]:
        return {
            "verifier_version": cfg.verifier_version,
            "hash_algorithm": cfg.hash_algorithm,
            "canonical_version": cfg.canonical_version,
            "commitment_version": cfg.commitment_version,
            "model_version": model.model_version,
        }

    @app.get("/evidence/status")
    def status(limit: int = 20) -> Dict[str, Any]:
        return {"recent_verifications": registry.get_history(limit=limit)}

    @app.get("/evidence/manifest/{investigation_id}", response_model=EvidenceManifest)
    def get_manifest(investigation_id: str) -> EvidenceManifest:
        m = registry.get_manifest(investigation_id)
        if m is None:
            raise HTTPException(status_code=404, detail=f"Manifest not found for {investigation_id}")
        return m

    @app.post("/evidence/commit", response_model=EvidenceManifest)
    def commit(req: CommitRequest) -> EvidenceManifest:
        try:
            return controller.commit_records(
                investigation_id=req.investigation_id,
                records=req.evidence_records,
                persist=True,
            )
        except DuplicateCommitmentError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.post("/evidence/verify-commitment", response_model=EvidenceIntegrityResult)
    def verify_commitment(req: VerifyCommitmentRequest) -> EvidenceIntegrityResult:
        return verify_integrity(
            records=req.evidence_records,
            manifest=req.manifest,
            expected_canonical_version=cfg.canonical_version,
        )

    @app.post("/evidence/necessity", response_model=EvidenceNecessityResult)
    def necessity(req: NecessityRequest) -> EvidenceNecessityResult:
        return analyze_necessity(
            records=req.evidence_records,
            full_fv=req.feature_vector,
            bayesian_engine=controller.bayesian_engine,
            config=cfg,
        )

    @app.post("/evidence/verify", response_model=VerificationReport)
    def verify(req: EvidenceVerificationRequest) -> VerificationReport:
        return controller.verify(req, persist=True)

    @app.post("/evidence/verify/batch", response_model=List[VerificationReport])
    def verify_batch(reqs: List[EvidenceVerificationRequest]) -> List[VerificationReport]:
        return [controller.verify(r, persist=True) for r in reqs]

    return app
