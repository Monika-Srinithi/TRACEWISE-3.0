"""Class-conditional split-conformal calibration artifact builder and persistence."""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Literal, Optional

from logistics_platform.common.schemas import utc_now_iso
from tracewise.abstention.nonconformity import NonconformityScorer
from tracewise.abstention.schemas import CalibrationArtifact, CalibrationManifest
from tracewise.twin.config import ALL_HYPOTHESES
from tracewise.twin.feature_extractor import FeatureExtractor
from tracewise.twin.fingerprint_model import TwinFingerprintModel
from tracewise.twin.schemas import ExperimentTelemetryRecord


def compute_file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_calibration_artifact(
    *,
    model: TwinFingerprintModel,
    model_path: Path,
    cal_records: List[ExperimentTelemetryRecord],
    dataset_path: Path,
    nonconformity_method: Literal["mahalanobis_norm", "neg_log_likelihood_per_dim"] = "mahalanobis_norm",
    calibration_version: str = "conformal-cal-v1.0",
    sample_interval_sec: float = 0.3,
) -> CalibrationArtifact:
    """Compute class-conditional nonconformity scores from an independent calibration cohort."""
    if not cal_records:
        raise ValueError("Calibration cohort must not be empty")

    seen_ids = set()
    seen_seeds = set()
    for rec in cal_records:
        if rec.experiment_id in seen_ids:
            raise ValueError(f"Duplicate experiment_id in calibration cohort: {rec.experiment_id}")
        if rec.seed in seen_seeds:
            raise ValueError(f"Duplicate seed in calibration cohort: {rec.seed}")
        seen_ids.add(rec.experiment_id)
        seen_seeds.add(rec.seed)

    extractor = FeatureExtractor(
        feature_version=model.feature_version,
        sample_interval_sec=sample_interval_sec,
    )
    scorer = NonconformityScorer(model, method=nonconformity_method)

    scores_by_hyp: Dict[str, List[float]] = defaultdict(list)
    for rec in cal_records:
        if rec.hypothesis_id not in ALL_HYPOTHESES:
            raise ValueError(f"Unexpected hypothesis_id in known-class calibration: {rec.hypothesis_id}")
        fv = extractor.extract(rec.samples, normal_medians=model.normal_medians)
        s_map = scorer.score_feature_vector(fv)
        scores_by_hyp[rec.hypothesis_id].append(s_map[rec.hypothesis_id])

    for h in ALL_HYPOTHESES:
        if not scores_by_hyp[h]:
            raise ValueError(f"Missing calibration records for hypothesis {h}")
        scores_by_hyp[h] = sorted(scores_by_hyp[h])

    seeds = [r.seed for r in cal_records]
    manifest = CalibrationManifest(
        calibration_version=calibration_version,
        created_at=utc_now_iso(),
        model_version=model.model_version,
        model_sha256=compute_file_sha256(model_path),
        feature_version=model.feature_version,
        nonconformity_method=nonconformity_method,
        dataset_path=dataset_path.as_posix(),
        total_calibration_runs=len(cal_records),
        runs_per_hypothesis={h: len(scores_by_hyp[h]) for h in ALL_HYPOTHESES},
        seed_range=[min(seeds), max(seeds)],
        experiment_ids=[r.experiment_id for r in cal_records],
        exchangeability_note=(
            "Class-conditional finite-sample conformal p-values assume exchangeability between "
            "each known class's independent live calibration runs and test observations from that class. "
            "Conformal coverage does not guarantee detection of out-of-model unknown faults."
        ),
    )
    return CalibrationArtifact(manifest=manifest, scores_by_hypothesis=dict(scores_by_hyp))


def save_calibration_artifact(artifact: CalibrationArtifact, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(artifact.model_dump_json(indent=2), encoding="utf-8")
    return path


def load_calibration_artifact(path: Path) -> CalibrationArtifact:
    return CalibrationArtifact.model_validate_json(path.read_text(encoding="utf-8"))
