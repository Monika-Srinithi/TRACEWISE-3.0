"""Likelihood estimation from Phase 3 learned twin fingerprints."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Literal

import numpy as np

from tracewise.twin.fingerprint_model import TwinFingerprintModel
from tracewise.twin.schemas import FeatureVector, HypothesisFingerprint


@dataclass(frozen=True)
class LikelihoodResult:
    hypothesis_id: str
    mode: Literal["NORMAL", "SINGLE", "PAIR"]
    log_likelihood: float
    mahalanobis_distance: float
    normalized_fit_score: float
    observed_feature_count: int


class LikelihoodEstimator:
    """Computes numerically stable log P(E | H) from learned twin fingerprints."""

    def __init__(
        self,
        model: TwinFingerprintModel,
        *,
        likelihood_mode: Literal["covariance_gaussian", "marginal_independent"] = "covariance_gaussian",
        log_likelihood_floor: float = -1e6,
    ) -> None:
        self.model = model
        self.likelihood_mode = likelihood_mode
        self.log_likelihood_floor = log_likelihood_floor

    def _score_one(self, fp: HypothesisFingerprint, fv: FeatureVector) -> LikelihoodResult:
        obs_indices: List[int] = []
        obs_names: List[str] = []
        for idx, fname in enumerate(self.model.feature_names):
            val = fv.values.get(fname)
            if val is not None and not math.isnan(float(val)) and not math.isinf(float(val)):
                obs_indices.append(idx)
                obs_names.append(fname)

        if not obs_indices:
            return LikelihoodResult(
                hypothesis_id=fp.hypothesis_id,
                mode=fp.mode,
                log_likelihood=self.log_likelihood_floor,
                mahalanobis_distance=1e3,
                normalized_fit_score=0.0,
                observed_feature_count=0,
            )

        x_z = np.array(
            [
                (float(fv.values[fname]) - self.model.normal_medians[fname]) / self.model.normal_scales[fname]  # type: ignore[arg-type]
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
        diff = x_z - mu_z
        cov_full = np.asarray(fp.cov_matrix, dtype=float)
        cov_sub = cov_full[np.ix_(obs_indices, obs_indices)]

        if self.likelihood_mode == "marginal_independent":
            diag_vars = np.maximum(np.diag(cov_sub), 1e-6)
            maha_sq = float(np.sum((diff ** 2) / diag_vars))
            logdet = float(np.sum(np.log(diag_vars)))
        else:
            # Covariance-aware multivariate Gaussian likelihood with jitter guard
            try:
                L = np.linalg.cholesky(cov_sub)
                sol = np.linalg.solve(L, diff)
                maha_sq = float(np.dot(sol, sol))
                logdet = float(2.0 * np.sum(np.log(np.diag(L))))
            except np.linalg.LinAlgError:
                cov_reg = cov_sub + 1e-3 * np.eye(len(obs_indices))
                sign, logdet = np.linalg.slogdet(cov_reg)
                logdet = float(logdet) if sign > 0 else 0.0
                maha_sq = float(diff.T @ np.linalg.solve(cov_reg, diff))

        d_obs = len(obs_indices)
        raw_ll = -0.5 * (d_obs * math.log(2.0 * math.pi) + logdet + maha_sq)
        clamped_ll = max(raw_ll, self.log_likelihood_floor)
        maha = math.sqrt(max(maha_sq, 0.0))
        fit_score = math.exp(-0.5 * min(maha_sq / max(d_obs, 1), 100.0))

        return LikelihoodResult(
            hypothesis_id=fp.hypothesis_id,
            mode=fp.mode,
            log_likelihood=round(clamped_ll, 6),
            mahalanobis_distance=round(maha, 4),
            normalized_fit_score=round(fit_score, 6),
            observed_feature_count=d_obs,
        )

    def evaluate(self, fv: FeatureVector) -> Dict[str, LikelihoodResult]:
        return {
            hyp_id: self._score_one(fp, fv)
            for hyp_id, fp in self.model.fingerprints.items()
        }
