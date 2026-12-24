"""Nonconformity score functions grounded in Phase 3 learned twin fingerprints."""

from __future__ import annotations

import math
from typing import Dict, Literal

from tracewise.diagnosis.likelihood import LikelihoodEstimator, LikelihoodResult
from tracewise.twin.fingerprint_model import TwinFingerprintModel
from tracewise.twin.schemas import FeatureVector


class NonconformityScorer:
    """Computes hypothesis-specific nonconformity scores from Phase 3 fingerprints."""

    def __init__(
        self,
        model: TwinFingerprintModel,
        *,
        method: Literal["mahalanobis_norm", "neg_log_likelihood_per_dim"] = "mahalanobis_norm",
    ) -> None:
        self.model = model
        self.method = method
        self._lik = LikelihoodEstimator(model, likelihood_mode="covariance_gaussian")

    def score_feature_vector(self, fv: FeatureVector) -> Dict[str, float]:
        lik_map: Dict[str, LikelihoodResult] = self._lik.evaluate(fv)
        scores: Dict[str, float] = {}
        for hyp_id, lr in lik_map.items():
            d_obs = max(lr.observed_feature_count, 1)
            if self.method == "mahalanobis_norm":
                # Dimension-normalized Mahalanobis distance so partial-coverage vectors remain comparable
                scores[hyp_id] = round(lr.mahalanobis_distance / math.sqrt(d_obs), 6)
            elif self.method == "neg_log_likelihood_per_dim":
                scores[hyp_id] = round(-lr.log_likelihood / d_obs, 6)
            else:
                raise ValueError(f"Unsupported nonconformity method: {self.method!r}")
        return scores
