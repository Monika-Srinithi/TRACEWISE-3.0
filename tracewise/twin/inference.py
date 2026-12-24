"""Reusable Twin Fingerprint inference interface (no root-cause decision)."""

from __future__ import annotations

import math
from typing import Dict, List

import numpy as np

from tracewise.twin.feature_extractor import FeatureExtractor
from tracewise.twin.fingerprint_model import TwinFingerprintModel
from tracewise.twin.schemas import (
    FingerprintInferenceResult,
    HypothesisFingerprint,
    HypothesisFitScore,
    TelemetrySample,
)


class FingerprintInferenceEngine:
    """Scores live telemetry sequences against learned twin fingerprints."""

    def __init__(self, model: TwinFingerprintModel, sample_interval_sec: float = 0.4) -> None:
        self.model = model
        self.extractor = FeatureExtractor(
            feature_version=model.feature_version,
            sample_interval_sec=sample_interval_sec,
        )

    def _score_hypothesis(
        self,
        fp: HypothesisFingerprint,
        obs_values: Dict[str, float | None],
    ) -> HypothesisFitScore:
        obs_indices: List[int] = []
        obs_names: List[str] = []
        for idx, fname in enumerate(self.model.feature_names):
            val = obs_values.get(fname)
            if val is not None and not math.isnan(float(val)):
                obs_indices.append(idx)
                obs_names.append(fname)

        if not obs_indices:
            return HypothesisFitScore(
                hypothesis_id=fp.hypothesis_id,
                mode=fp.mode,
                log_likelihood=-1e6,
                mahalanobis_distance=1e3,
                normalized_fit_score=0.0,
                observed_feature_count=0,
                strongest_matching_features=[],
            )

        x_z = np.array(
            [
                (float(obs_values[fname]) - self.model.normal_medians[fname]) / self.model.normal_scales[fname]  # type: ignore[arg-type]
                for fname in obs_names
            ],
            dtype=float,
        )
        mu_z = np.array(
            [
                (fp.mean[fname] - self.model.normal_medians[fname]) / self.model.normal_scales[fname]
                for fname in obs_names
            ],
            dtype=float,
        )
        cov_full = np.asarray(fp.cov_matrix, dtype=float)
        cov_sub = cov_full[np.ix_(obs_indices, obs_indices)]
        cov_sub_inv = np.linalg.inv(cov_sub)

        diff = x_z - mu_z
        maha_sq = float(diff.T @ cov_sub_inv @ diff)
        maha = math.sqrt(max(maha_sq, 0.0))

        sign, logdet = np.linalg.slogdet(cov_sub)
        if sign <= 0:
            logdet = 0.0
        d_obs = len(obs_indices)
        log_lik = -0.5 * (d_obs * math.log(2.0 * math.pi) + logdet + maha_sq)
        fit_score = math.exp(-0.5 * maha_sq / max(d_obs, 1))

        # Strongest matching features = smallest standardized deviation from hypothesis mean
        per_feat_dev = []
        for fname, xv, muv in zip(obs_names, x_z, mu_z):
            std_z = max(fp.std[fname] / self.model.normal_scales[fname], 0.25)
            per_feat_dev.append((abs(xv - muv) / std_z, fname))
        per_feat_dev.sort(key=lambda t: t[0])
        top_features = [fname for _, fname in per_feat_dev[:3]]

        return HypothesisFitScore(
            hypothesis_id=fp.hypothesis_id,
            mode=fp.mode,
            log_likelihood=round(log_lik, 4),
            mahalanobis_distance=round(maha, 4),
            normalized_fit_score=round(fit_score, 6),
            observed_feature_count=d_obs,
            strongest_matching_features=top_features,
        )

    def infer(self, samples: List[TelemetrySample]) -> FingerprintInferenceResult:
        fv = self.extractor.extract(samples, normal_medians=self.model.normal_medians)
        normal_fp = self.model.fingerprints["NORMAL"]
        normal_fit = self._score_hypothesis(normal_fp, fv.values)

        hyp_fits: Dict[str, HypothesisFitScore] = {}
        for hyp_id, fp in self.model.fingerprints.items():
            if hyp_id == "NORMAL":
                continue
            hyp_fits[hyp_id] = self._score_hypothesis(fp, fv.values)

        return FingerprintInferenceResult(
            model_version=self.model.model_version,
            feature_version=self.model.feature_version,
            observation_coverage=fv.coverage,
            feature_vector=fv,
            normal_fit=normal_fit,
            hypothesis_fits=hyp_fits,
        )
