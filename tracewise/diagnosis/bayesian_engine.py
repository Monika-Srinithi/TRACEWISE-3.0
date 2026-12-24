"""Core Phase 4 Bayesian Differential Diagnosis Engine."""

from __future__ import annotations

from collections import defaultdict
from typing import Dict, List, Literal, Optional

from tracewise.diagnosis.config import DiagnosisConfig
from tracewise.diagnosis.evidence_analyzer import analyze_evidence
from tracewise.diagnosis.likelihood import LikelihoodEstimator, LikelihoodResult
from tracewise.diagnosis.posterior import compute_posterior
from tracewise.diagnosis.priors import build_priors
from tracewise.diagnosis.schemas import (
    DiagnosisResponse,
    HypothesisPosterior,
)
from tracewise.twin.config import ALL_HYPOTHESES
from tracewise.twin.feature_extractor import FeatureExtractor
from tracewise.twin.fingerprint_model import TwinFingerprintModel
from tracewise.twin.schemas import FeatureVector, TelemetrySample


def _split_non_overlapping_windows(
    samples: List[TelemetrySample], window_size: int
) -> List[List[TelemetrySample]]:
    if len(samples) <= window_size:
        return [samples]
    windows: List[List[TelemetrySample]] = []
    for start in range(0, len(samples), window_size):
        chunk = samples[start : start + window_size]
        if len(chunk) >= 2 or not windows:
            windows.append(chunk)
        else:
            # Merge single trailing sample into last window to preserve valid slope/rate
            windows[-1].extend(chunk)
    return windows


class BayesianDiagnosisEngine:
    """Computes Bayesian posteriors over all 16 hypotheses from live telemetry."""

    def __init__(
        self,
        model: TwinFingerprintModel,
        config: Optional[DiagnosisConfig] = None,
        *,
        likelihood_mode: Literal["covariance_gaussian", "marginal_independent"] = "covariance_gaussian",
    ) -> None:
        self.model = model
        self.config = config or DiagnosisConfig()
        self.extractor = FeatureExtractor(
            feature_version=model.feature_version,
            sample_interval_sec=self.config.sample_interval_sec,
        )
        self.likelihood_estimator = LikelihoodEstimator(
            model,
            likelihood_mode=likelihood_mode,
            log_likelihood_floor=self.config.log_likelihood_floor,
        )

    def _build_response(
        self,
        *,
        agg_ll: Dict[str, float],
        last_results: Dict[str, LikelihoodResult],
        summary_fv: FeatureVector,
        priors: Dict[str, float],
        prior_scheme: str,
        window_count: int,
    ) -> DiagnosisResponse:
        posteriors_map, entropy, margin = compute_posterior(agg_ll, priors)

        ranked_items = sorted(
            ALL_HYPOTHESES,
            key=lambda h: (posteriors_map[h], agg_ll[h]),
            reverse=True,
        )
        posteriors_list: List[HypothesisPosterior] = []
        for rank_idx, hyp_id in enumerate(ranked_items, start=1):
            lr = last_results[hyp_id]
            posteriors_list.append(
                HypothesisPosterior(
                    hypothesis_id=hyp_id,
                    mode=lr.mode,
                    prior_probability=round(priors[hyp_id], 6),
                    log_likelihood=round(agg_ll[hyp_id], 6),
                    posterior_probability=round(posteriors_map[hyp_id], 6),
                    rank=rank_idx,
                    mahalanobis_distance=lr.mahalanobis_distance,
                    normalized_fit_score=lr.normalized_fit_score,
                )
            )

        explanations = analyze_evidence(summary_fv, self.model, posteriors_list, top_k=3)
        leader = posteriors_list[0]

        return DiagnosisResponse(
            status="OK",
            message=f"Ranked {len(posteriors_list)} hypotheses; leading={leader.hypothesis_id} (P={leader.posterior_probability:.4f})",
            leading_hypothesis=leader.hypothesis_id,
            leading_posterior=leader.posterior_probability,
            posterior_entropy=entropy,
            top1_top2_margin=margin,
            observation_coverage=summary_fv.coverage,
            window_count=window_count,
            model_version=self.model.model_version,
            engine_version=self.config.engine_version,
            prior_scheme=prior_scheme,
            posteriors=posteriors_list,
            explanations=explanations,
        )

    def diagnose_feature_vector(
        self,
        fv: FeatureVector,
        *,
        prior_scheme: str = "uniform",
        custom_priors: Optional[Dict[str, float]] = None,
    ) -> DiagnosisResponse:
        priors = build_priors(prior_scheme, custom_priors)
        if fv.coverage < self.config.min_observation_coverage or fv.sample_count <= 0:
            return DiagnosisResponse(
                status="INSUFFICIENT_EVIDENCE",
                message=f"Observation coverage {fv.coverage:.2f} below minimum {self.config.min_observation_coverage:.2f}",
                observation_coverage=fv.coverage,
                window_count=0,
                model_version=self.model.model_version,
                engine_version=self.config.engine_version,
                prior_scheme=prior_scheme,
            )

        lik_res = self.likelihood_estimator.evaluate(fv)
        agg_ll = {h: lik_res[h].log_likelihood for h in ALL_HYPOTHESES}
        return self._build_response(
            agg_ll=agg_ll,
            last_results=lik_res,
            summary_fv=fv,
            priors=priors,
            prior_scheme=prior_scheme,
            window_count=1,
        )

    def diagnose_samples(
        self,
        samples: List[TelemetrySample],
        *,
        prior_scheme: str = "uniform",
        custom_priors: Optional[Dict[str, float]] = None,
        window_size: Optional[int] = None,
    ) -> DiagnosisResponse:
        priors = build_priors(prior_scheme, custom_priors)
        if not samples:
            return DiagnosisResponse(
                status="INSUFFICIENT_EVIDENCE",
                message="No telemetry samples provided",
                observation_coverage=0.0,
                window_count=0,
                model_version=self.model.model_version,
                engine_version=self.config.engine_version,
                prior_scheme=prior_scheme,
            )

        w_size = window_size or self.config.temporal_window_size
        windows = _split_non_overlapping_windows(samples, w_size)

        agg_ll: Dict[str, float] = defaultdict(float)
        valid_windows = 0
        last_res: Optional[Dict[str, LikelihoodResult]] = None

        for win in windows:
            fv_w = self.extractor.extract(win, normal_medians=self.model.normal_medians)
            if fv_w.coverage < self.config.min_observation_coverage:
                continue
            res_w = self.likelihood_estimator.evaluate(fv_w)
            for h in ALL_HYPOTHESES:
                agg_ll[h] += res_w[h].log_likelihood
            last_res = res_w
            valid_windows += 1

        summary_fv = self.extractor.extract(samples, normal_medians=self.model.normal_medians)
        if valid_windows == 0 or last_res is None:
            return DiagnosisResponse(
                status="INSUFFICIENT_EVIDENCE",
                message=f"All {len(windows)} telemetry window(s) below minimum coverage {self.config.min_observation_coverage:.2f}",
                observation_coverage=summary_fv.coverage,
                window_count=0,
                model_version=self.model.model_version,
                engine_version=self.config.engine_version,
                prior_scheme=prior_scheme,
            )

        full_res = self.likelihood_estimator.evaluate(summary_fv)
        return self._build_response(
            agg_ll=dict(agg_ll),
            last_results=full_res,
            summary_fv=summary_fv,
            priors=priors,
            prior_scheme=prior_scheme,
            window_count=valid_windows,
        )
