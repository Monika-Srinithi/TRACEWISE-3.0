"""Integrated Bayesian + Conformal Verified Diagnosis Gate."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional

from tracewise.abstention.calibration import compute_file_sha256
from tracewise.abstention.config import AbstentionConfig
from tracewise.abstention.conformal_engine import compute_all_p_values
from tracewise.abstention.decision_policy import evaluate_decision_policy
from tracewise.abstention.nonconformity import NonconformityScorer
from tracewise.abstention.prediction_set import build_prediction_set, validate_significance_level
from tracewise.abstention.schemas import (
    CalibrationArtifact,
    ConformalHypothesisScore,
    DecisionStatus,
    VerifiedDiagnosisResponse,
)
from tracewise.abstention.unknown_detector import assess_unknown_risk
from tracewise.diagnosis.bayesian_engine import BayesianDiagnosisEngine
from tracewise.diagnosis.config import DiagnosisConfig
from tracewise.twin.config import ALL_HYPOTHESES
from tracewise.twin.feature_extractor import FeatureExtractor
from tracewise.twin.fingerprint_model import TwinFingerprintModel
from tracewise.twin.schemas import FeatureVector, TelemetrySample


class ModelCalibrationMismatchError(ValueError):
    """Raised when CalibrationArtifact does not match the frozen TwinFingerprintModel."""


class VerifiedDiagnosisGate:
    """Combines Phase 4 Bayesian posteriors with Phase 5 conformal compatibility."""

    def __init__(
        self,
        *,
        model: TwinFingerprintModel,
        calibration: CalibrationArtifact,
        config: Optional[AbstentionConfig] = None,
        model_path: Optional[Path] = None,
    ) -> None:
        self.cfg = config or AbstentionConfig()
        if calibration.manifest.model_version != model.model_version:
            raise ModelCalibrationMismatchError(
                f"Model version mismatch: model={model.model_version!r} vs cal={calibration.manifest.model_version!r}"
            )
        if calibration.manifest.feature_version != model.feature_version:
            raise ModelCalibrationMismatchError(
                f"Feature version mismatch: model={model.feature_version!r} vs cal={calibration.manifest.feature_version!r}"
            )
        if model_path is not None:
            actual_sha = compute_file_sha256(model_path)
            if actual_sha != calibration.manifest.model_sha256:
                raise ModelCalibrationMismatchError(
                    f"Model SHA-256 mismatch: file={actual_sha[:12]} vs cal={calibration.manifest.model_sha256[:12]}"
                )

        self.model = model
        self.calibration = calibration
        self.extractor = FeatureExtractor(
            feature_version=model.feature_version,
            sample_interval_sec=self.cfg.sample_interval_sec,
        )
        self.scorer = NonconformityScorer(
            model,
            method=calibration.manifest.nonconformity_method,  # type: ignore[arg-type]
        )
        self.bayesian_engine = BayesianDiagnosisEngine(
            model,
            config=DiagnosisConfig(
                sample_interval_sec=self.cfg.sample_interval_sec,
                min_observation_coverage=self.cfg.min_observation_coverage,
                posterior_concentration_threshold=self.cfg.posterior_accept_threshold,
            ),
        )

    def _evaluate_from_fv(
        self,
        *,
        fv: FeatureVector,
        bayes_resp_status: str,
        leading_hyp: Optional[str],
        leading_post: float,
        bayes_posteriors: list,
        alpha: float,
    ) -> VerifiedDiagnosisResponse:
        validate_significance_level(alpha)
        if (
            bayes_resp_status == "INSUFFICIENT_EVIDENCE"
            or fv.sample_count <= 0
            or fv.coverage < self.cfg.min_observation_coverage
        ):
            assessment = assess_unknown_risk(
                prediction_set=[],
                p_values={},
                observation_coverage=fv.coverage,
                sample_count=fv.sample_count,
                min_coverage=self.cfg.min_observation_coverage,
            )
            return VerifiedDiagnosisResponse(
                decision_status=DecisionStatus.INSUFFICIENT_EVIDENCE,
                accepted_hypothesis=None,
                leading_bayesian_hypothesis=leading_hyp,
                leading_bayesian_posterior=leading_post,
                significance_level=alpha,
                prediction_set=[],
                prediction_set_size=0,
                prediction_set_type="EMPTY",
                observation_coverage=fv.coverage,
                evidence_quality=assessment.evidence_quality,
                explanation=assessment.reason,
                model_version=self.model.model_version,
                calibration_version=self.calibration.manifest.calibration_version,
                nonconformity_method=self.calibration.manifest.nonconformity_method,
                conformal_scores=[],
                bayesian_posteriors=bayes_posteriors,
            )

        nonconf_scores = self.scorer.score_feature_vector(fv)
        p_values = compute_all_p_values(nonconf_scores, self.calibration.scores_by_hypothesis)
        pred_set, set_type = build_prediction_set(p_values, alpha)

        assessment = assess_unknown_risk(
            prediction_set=pred_set,
            p_values=p_values,
            observation_coverage=fv.coverage,
            sample_count=fv.sample_count,
            min_coverage=self.cfg.min_observation_coverage,
        )
        decision = evaluate_decision_policy(
            assessment=assessment,
            prediction_set=pred_set,
            p_values=p_values,
            leading_bayesian_hypothesis=leading_hyp,
            leading_bayesian_posterior=leading_post,
            posterior_accept_threshold=self.cfg.posterior_accept_threshold,
        )

        pred_set_lookup = set(pred_set)
        conformal_list = [
            ConformalHypothesisScore(
                hypothesis_id=h,
                nonconformity_score=nonconf_scores[h],
                conformal_p_value=p_values[h],
                calibration_n=len(self.calibration.scores_by_hypothesis[h]),
                in_prediction_set=(h in pred_set_lookup),
            )
            for h in sorted(ALL_HYPOTHESES, key=lambda k: (-p_values[k], k))
        ]

        return VerifiedDiagnosisResponse(
            decision_status=decision.status,
            accepted_hypothesis=decision.accepted_hypothesis,
            leading_bayesian_hypothesis=leading_hyp,
            leading_bayesian_posterior=leading_post,
            significance_level=alpha,
            prediction_set=pred_set,
            prediction_set_size=len(pred_set),
            prediction_set_type=set_type,
            observation_coverage=fv.coverage,
            evidence_quality=assessment.evidence_quality,
            explanation=decision.explanation,
            model_version=self.model.model_version,
            calibration_version=self.calibration.manifest.calibration_version,
            nonconformity_method=self.calibration.manifest.nonconformity_method,
            conformal_scores=conformal_list,
            bayesian_posteriors=bayes_posteriors,
        )

    def diagnose_samples(
        self,
        samples: List[TelemetrySample],
        *,
        prior_scheme: str = "uniform",
        custom_priors: Optional[Dict[str, float]] = None,
        significance_level: Optional[float] = None,
    ) -> VerifiedDiagnosisResponse:
        alpha = significance_level if significance_level is not None else self.cfg.significance_level
        fv = self.extractor.extract(samples, normal_medians=self.model.normal_medians)
        bayes_resp = self.bayesian_engine.diagnose_samples(
            samples, prior_scheme=prior_scheme, custom_priors=custom_priors
        )
        return self._evaluate_from_fv(
            fv=fv,
            bayes_resp_status=bayes_resp.status,
            leading_hyp=bayes_resp.leading_hypothesis,
            leading_post=bayes_resp.leading_posterior,
            bayes_posteriors=bayes_resp.posteriors,
            alpha=alpha,
        )

    def diagnose_feature_vector(
        self,
        fv: FeatureVector,
        *,
        prior_scheme: str = "uniform",
        custom_priors: Optional[Dict[str, float]] = None,
        significance_level: Optional[float] = None,
    ) -> VerifiedDiagnosisResponse:
        alpha = significance_level if significance_level is not None else self.cfg.significance_level
        bayes_resp = self.bayesian_engine.diagnose_feature_vector(
            fv, prior_scheme=prior_scheme, custom_priors=custom_priors
        )
        return self._evaluate_from_fv(
            fv=fv,
            bayes_resp_status=bayes_resp.status,
            leading_hyp=bayes_resp.leading_hypothesis,
            leading_post=bayes_resp.leading_posterior,
            bayes_posteriors=bayes_resp.posteriors,
            alpha=alpha,
        )
