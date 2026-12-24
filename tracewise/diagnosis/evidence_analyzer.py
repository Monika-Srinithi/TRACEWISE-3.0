"""Deterministic evidence analyzer explaining supporting, contradicting, and distinguishing features."""

from __future__ import annotations

import math
from typing import List

from tracewise.diagnosis.schemas import (
    EvidenceExplanation,
    FeatureEvidenceItem,
    HypothesisPosterior,
)
from tracewise.twin.fingerprint_model import TwinFingerprintModel
from tracewise.twin.schemas import FeatureVector


def analyze_evidence(
    fv: FeatureVector,
    model: TwinFingerprintModel,
    ranked_posteriors: List[HypothesisPosterior],
    *,
    top_k: int = 3,
) -> List[EvidenceExplanation]:
    """Generate structured evidence explanations for the top-k ranked hypotheses."""
    explanations: List[EvidenceExplanation] = []
    if not ranked_posteriors:
        return explanations

    runner_up_id = ranked_posteriors[1].hypothesis_id if len(ranked_posteriors) > 1 else None

    for item in ranked_posteriors[:top_k]:
        fp = model.fingerprints[item.hypothesis_id]
        supporting: List[FeatureEvidenceItem] = []
        contradicting: List[FeatureEvidenceItem] = []

        for fname in model.feature_names:
            obs = fv.values.get(fname)
            if obs is None or math.isnan(float(obs)):
                continue
            hyp_mean = fp.mean[fname]
            scale = max(fp.std[fname], model.normal_scales[fname] * 0.5, 1e-3)
            z = (float(obs) - hyp_mean) / scale
            ev_item = FeatureEvidenceItem(
                feature=fname,
                observed_value=round(float(obs), 4),
                hypothesis_mean=round(hyp_mean, 4),
                z_score=round(z, 3),
            )
            if abs(z) <= 1.0:
                supporting.append(ev_item)
            elif abs(z) > 2.0:
                contradicting.append(ev_item)

        supporting.sort(key=lambda x: abs(x.z_score))
        contradicting.sort(key=lambda x: abs(x.z_score), reverse=True)

        distinguishing: List[str] = []
        if runner_up_id and runner_up_id != item.hypothesis_id:
            fp_other = model.fingerprints[runner_up_id]
            sep_scores = []
            for fname in model.feature_names:
                s1 = max(fp.std[fname], model.normal_scales[fname] * 0.5, 1e-3)
                s2 = max(fp_other.std[fname], model.normal_scales[fname] * 0.5, 1e-3)
                sep = abs(fp.mean[fname] - fp_other.mean[fname]) / math.sqrt(s1 * s1 + s2 * s2)
                sep_scores.append((sep, fname))
            sep_scores.sort(key=lambda t: t[0], reverse=True)
            distinguishing = [f for _, f in sep_scores[:3]]

        competing = [
            other.hypothesis_id
            for other in ranked_posteriors
            if other.hypothesis_id != item.hypothesis_id
            and (
                abs(other.posterior_probability - item.posterior_probability) <= 0.15
                or other.posterior_probability >= 0.10
            )
        ]

        explanations.append(
            EvidenceExplanation(
                hypothesis_id=item.hypothesis_id,
                rank=item.rank,
                posterior_probability=item.posterior_probability,
                supporting_features=supporting[:5],
                contradicting_features=contradicting[:5],
                missing_features=list(fv.missing_features),
                distinguishing_features=distinguishing,
                competing_hypotheses=competing[:4],
            )
        )

    return explanations
