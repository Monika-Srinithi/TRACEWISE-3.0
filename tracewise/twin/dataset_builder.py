"""Dataset split builder with strict train/calibration/evaluation isolation checks."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from logistics_platform.common.schemas import utc_now_iso
from tracewise.twin.config import ALL_HYPOTHESES, SPLIT_SEED_RANGES
from tracewise.twin.schemas import ExperimentTelemetryRecord


class DatasetLeakageError(ValueError):
    """Raised when experiment IDs, seeds, or windows leak across dataset splits."""


def validate_split_isolation(
    train_records: List[ExperimentTelemetryRecord],
    calibration_records: List[ExperimentTelemetryRecord],
    evaluation_records: List[ExperimentTelemetryRecord],
) -> Dict[str, Any]:
    """Verify zero experiment-ID overlap, zero seed overlap, and valid seed ranges."""
    splits = {
        "train": train_records,
        "calibration": calibration_records,
        "evaluation": evaluation_records,
    }
    seen_exp_ids: Dict[str, str] = {}
    seen_seeds: Dict[int, str] = {}

    for split_name, recs in splits.items():
        low, high = SPLIT_SEED_RANGES[split_name]
        for rec in recs:
            if rec.split != split_name:
                raise DatasetLeakageError(
                    f"Record {rec.experiment_id} has split={rec.split!r} inside {split_name!r}"
                )
            if not (low <= rec.seed <= high):
                raise DatasetLeakageError(
                    f"Record {rec.experiment_id} seed={rec.seed} outside {split_name} range [{low}, {high}]"
                )
            if rec.experiment_id in seen_exp_ids:
                raise DatasetLeakageError(
                    f"Experiment ID {rec.experiment_id} leaked between {seen_exp_ids[rec.experiment_id]} and {split_name}"
                )
            if rec.seed in seen_seeds:
                raise DatasetLeakageError(
                    f"Seed {rec.seed} leaked between {seen_seeds[rec.seed]} and {split_name}"
                )
            seen_exp_ids[rec.experiment_id] = split_name
            seen_seeds[rec.seed] = split_name

    return {
        "train_count": len(train_records),
        "calibration_count": len(calibration_records),
        "evaluation_count": len(evaluation_records),
        "unique_experiments": len(seen_exp_ids),
        "hypotheses_covered": {
            s: sorted({r.hypothesis_id for r in recs}) for s, recs in splits.items()
        },
        "leakage_free": True,
    }


def save_dataset_split(
    path: Path,
    split_name: str,
    records: List[ExperimentTelemetryRecord],
    *,
    metadata: Optional_Dict = None,
) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "split": split_name,
        "saved_at": utc_now_iso(),
        "record_count": len(records),
        "metadata": metadata or {},
        "records": [r.model_dump() for r in records],
    }
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return path


def load_dataset_split(path: Path) -> List[ExperimentTelemetryRecord]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return [ExperimentTelemetryRecord.model_validate(r) for r in raw["records"]]


Optional_Dict = Dict[str, Any] | None
