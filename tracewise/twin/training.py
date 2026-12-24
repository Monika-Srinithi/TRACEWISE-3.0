"""Data-driven training pipeline for TwinFingerprintModel (uses train split ONLY)."""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Dict, List, Optional

import numpy as np

from logistics_platform.common.schemas import utc_now_iso
from tracewise.twin.config import ALL_HYPOTHESES, PAIR_FAULTS, TwinConfig, pair_hypothesis_id
from tracewise.twin.feature_extractor import CANONICAL_LABEL_SIGNALS, FeatureExtractor
from tracewise.twin.fingerprint_model import MODEL_FEATURES, TwinFingerprintModel
from tracewise.twin.schemas import ExperimentTelemetryRecord, HypothesisFingerprint

CATEGORICAL_VOCAB = ("Stopped", "Down", "Flat", "Up", "Missing")


def _fit_hypothesis_fingerprint(
    hypothesis_id: str,
    records: List[ExperimentTelemetryRecord],
    extractor: FeatureExtractor,
    normal_medians: Dict[str, float],
    normal_scales: Dict[str, float],
    cov_shrinkage: float,
) -> HypothesisFingerprint:
    feat_names = list(MODEL_FEATURES)
    n = len(records)
    d = len(feat_names)
    raw_mat = np.full((n, d), np.nan, dtype=float)
    cat_counts: Dict[str, Dict[str, int]] = {
        sig: {lbl: 0 for lbl in CATEGORICAL_VOCAB} for sig in CANONICAL_LABEL_SIGNALS
    }

    for i, rec in enumerate(records):
        fv = extractor.extract(rec.samples, normal_medians=normal_medians)
        for j, fname in enumerate(feat_names):
            val = fv.values.get(fname)
            if val is not None:
                raw_mat[i, j] = float(val)
        for sig in CANONICAL_LABEL_SIGNALS:
            lbl = fv.categorical_labels.get(sig, "Missing")
            cat_counts[sig][lbl] = cat_counts[sig].get(lbl, 0) + 1

    mean_d: Dict[str, float] = {}
    std_d: Dict[str, float] = {}
    med_d: Dict[str, float] = {}
    mad_d: Dict[str, float] = {}
    q25_d: Dict[str, float] = {}
    q75_d: Dict[str, float] = {}

    imputed_raw = raw_mat.copy()
    for j, fname in enumerate(feat_names):
        col = raw_mat[:, j]
        valid = col[~np.isnan(col)]
        if len(valid) == 0:
            fill = normal_medians.get(fname, 0.0)
            mean_d[fname] = float(fill)
            std_d[fname] = 0.0
            med_d[fname] = float(fill)
            mad_d[fname] = 0.0
            q25_d[fname] = float(fill)
            q75_d[fname] = float(fill)
            imputed_raw[:, j] = fill
        else:
            med = float(np.median(valid))
            mean_d[fname] = float(np.mean(valid))
            std_d[fname] = float(np.std(valid))
            med_d[fname] = med
            mad_d[fname] = float(np.median(np.abs(valid - med)))
            q25_d[fname] = float(np.percentile(valid, 25))
            q75_d[fname] = float(np.percentile(valid, 75))
            nan_mask = np.isnan(imputed_raw[:, j])
            imputed_raw[nan_mask, j] = med

    # Standardize using normal-baseline scales so covariance is well-conditioned
    z_mat = np.zeros_like(imputed_raw)
    for j, fname in enumerate(feat_names):
        z_mat[:, j] = (imputed_raw[:, j] - normal_medians[fname]) / normal_scales[fname]

    if n >= 2:
        sample_cov = np.cov(z_mat, rowvar=False, ddof=1)
        if sample_cov.ndim == 0:
            sample_cov = np.array([[float(sample_cov)]])
    else:
        sample_cov = np.eye(d, dtype=float)

    diag_cov = np.diag(np.diag(sample_cov))
    reg_cov = (1.0 - cov_shrinkage) * sample_cov + cov_shrinkage * diag_cov + 0.50 * np.eye(d)
    cov_inv = np.linalg.inv(reg_cov)

    # Laplace-smoothed categorical probabilities
    cat_probs: Dict[str, Dict[str, float]] = {}
    for sig in CANONICAL_LABEL_SIGNALS:
        total = sum(cat_counts[sig].values()) + len(CATEGORICAL_VOCAB)
        cat_probs[sig] = {
            lbl: round((cat_counts[sig][lbl] + 1.0) / total, 6) for lbl in CATEGORICAL_VOCAB
        }

    uncertainty = float(np.trace(reg_cov) / max(np.sqrt(n), 1.0))
    mode = records[0].mode

    return HypothesisFingerprint(
        hypothesis_id=hypothesis_id,
        mode=mode,
        sample_count=n,
        feature_names=feat_names,
        mean=mean_d,
        std=std_d,
        median=med_d,
        mad=mad_d,
        q25=q25_d,
        q75=q75_d,
        cov_matrix=reg_cov.tolist(),
        cov_inv=cov_inv.tolist(),
        categorical_probs=cat_probs,
        uncertainty=round(uncertainty, 4),
        training_provenance={
            "experiment_ids": [r.experiment_id for r in records],
            "seeds": [r.seed for r in records],
        },
    )


def train_fingerprint_model(
    train_records: List[ExperimentTelemetryRecord],
    config: Optional[TwinConfig] = None,
) -> TwinFingerprintModel:
    """Train TwinFingerprintModel exclusively on the training dataset split."""
    cfg = config or TwinConfig()
    for rec in train_records:
        if rec.split != "train":
            raise ValueError(f"Training received non-train record {rec.experiment_id} (split={rec.split!r})")

    by_hyp: Dict[str, List[ExperimentTelemetryRecord]] = defaultdict(list)
    for rec in train_records:
        by_hyp[rec.hypothesis_id].append(rec)

    if "NORMAL" not in by_hyp or not by_hyp["NORMAL"]:
        raise ValueError("Training dataset must include NORMAL baseline records")

    extractor = FeatureExtractor(
        feature_version=cfg.feature_version,
        sample_interval_sec=cfg.sample_interval_sec,
    )

    # 1. Compute normal medians & scales from NORMAL training runs
    normal_fvs = [extractor.extract(r.samples) for r in by_hyp["NORMAL"]]
    normal_medians: Dict[str, float] = {}
    normal_scales: Dict[str, float] = {}
    for fname in MODEL_FEATURES:
        vals = [float(fv.values[fname]) for fv in normal_fvs if fv.values.get(fname) is not None]
        if vals:
            med = float(np.median(vals))
            std = float(np.std(vals))
            normal_medians[fname] = med
            normal_scales[fname] = max(std, abs(med) * 0.15, 0.05)
        else:
            normal_medians[fname] = 0.0
            normal_scales[fname] = 1.0

    # 2. Fit fingerprints for NORMAL + all present fault hypotheses
    fingerprints: Dict[str, HypothesisFingerprint] = {}
    for hyp_id in ALL_HYPOTHESES:
        recs = by_hyp.get(hyp_id, [])
        if not recs:
            continue
        fingerprints[hyp_id] = _fit_hypothesis_fingerprint(
            hyp_id, recs, extractor, normal_medians, normal_scales, cfg.cov_shrinkage
        )

    # 3. Quantify pair-fault non-additivity vs sum of single-fault deltas
    pair_non_add: Dict[str, float] = {}
    if "NORMAL" in fingerprints:
        norm_fp = fingerprints["NORMAL"]
        for f1, f2 in PAIR_FAULTS:
            pid = pair_hypothesis_id(f1, f2)
            if pid in fingerprints and f1 in fingerprints and f2 in fingerprints:
                d_pair = np.array(
                    [(fingerprints[pid].mean[k] - norm_fp.mean[k]) / normal_scales[k] for k in MODEL_FEATURES]
                )
                d_sum = np.array(
                    [
                        ((fingerprints[f1].mean[k] - norm_fp.mean[k]) + (fingerprints[f2].mean[k] - norm_fp.mean[k]))
                        / normal_scales[k]
                        for k in MODEL_FEATURES
                    ]
                )
                denom = max(float(np.linalg.norm(d_sum)), 1e-6)
                pair_non_add[pid] = round(float(np.linalg.norm(d_pair - d_sum) / denom), 4)

    return TwinFingerprintModel(
        model_version=cfg.model_version,
        feature_version=cfg.feature_version,
        trained_at=utc_now_iso(),
        feature_names=list(MODEL_FEATURES),
        normal_medians=normal_medians,
        normal_scales=normal_scales,
        fingerprints=fingerprints,
        pair_non_additivity=pair_non_add,
        training_metadata={
            "train_record_count": len(train_records),
            "hypotheses_trained": sorted(fingerprints.keys()),
            "cov_shrinkage": cfg.cov_shrinkage,
        },
    )
