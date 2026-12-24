"""Controlled leave-one-out evidence necessity and diagnostic sensitivity analyzer."""

from __future__ import annotations

import math
from collections import Counter
from typing import Dict, List, Optional

from tracewise.diagnosis.bayesian_engine import BayesianDiagnosisEngine
from tracewise.evidence_verification.config import VerificationConfig
from tracewise.evidence_verification.schemas import (
    EvidenceNecessityItem,
    EvidenceNecessityResult,
    EvidenceRecord,
    NecessityClass,
)
from tracewise.twin.fingerprint_model import MODEL_FEATURES
from tracewise.twin.schemas import FeatureVector


def _remove_feature(fv: FeatureVector, feature_name: str) -> FeatureVector:
    new_vals = dict(fv.values)
    new_vals[feature_name] = None
    missing = [k for k in MODEL_FEATURES if new_vals.get(k) is None]
    cov = round((len(MODEL_FEATURES) - len(missing)) / len(MODEL_FEATURES), 4)
    new_vals["missing_signal_fraction"] = round(1.0 - cov, 4)
    return fv.model_copy(
        update={
            "values": new_vals,
            "missing_features": missing,
            "coverage": cov,
        }
    )


def _tvd(p: Dict[str, float], q: Dict[str, float]) -> float:
    return 0.5 * sum(abs(p[h] - q[h]) for h in p)


def _kl(p: Dict[str, float], q: Dict[str, float]) -> float:
    eps = 1e-12
    return sum(max(p[h], eps) * math.log(max(p[h], eps) / max(q[h], eps)) for h in p)


def analyze_necessity(
    *,
    records: List[EvidenceRecord],
    full_fv: FeatureVector,
    bayesian_engine: BayesianDiagnosisEngine,
    config: Optional[VerificationConfig] = None,
) -> EvidenceNecessityResult:
    """Assess diagnostic necessity of each evidence record via leave-one-out removal."""
    cfg = config or VerificationConfig()
    full_resp = bayesian_engine.diagnose_feature_vector(full_fv)

    if full_resp.status != "OK" or not full_resp.posteriors:
        items = [
            EvidenceNecessityItem(
                evidence_id=r.evidence_id,
                target_feature_name=r.target_feature_name,
                overlap_group=r.overlap_group,
                classification=NecessityClass.INCONCLUSIVE,
                rationale="Baseline diagnosis has insufficient evidence for leave-one-out comparison.",
            )
            for r in records
        ]
        return EvidenceNecessityResult(
            leading_hypothesis=full_resp.leading_hypothesis,
            items=items,
            inconclusive_count=len(items),
        )

    p_full = {p.hypothesis_id: p.posterior_probability for p in full_resp.posteriors}
    top_before = full_resp.leading_hypothesis
    top_prob_before = full_resp.leading_posterior
    ent_before = full_resp.posterior_entropy

    # Count overlap_group occurrences to respect correlated evidence groups
    group_counts = Counter(r.overlap_group for r in records)

    items: List[EvidenceNecessityItem] = []
    counts = Counter()

    for rec in records:
        if rec.is_duplicate or not rec.statistically_integrated:
            cls = NecessityClass.REDUNDANT
            counts[cls] += 1
            items.append(
                EvidenceNecessityItem(
                    evidence_id=rec.evidence_id,
                    target_feature_name=rec.target_feature_name,
                    overlap_group=rec.overlap_group,
                    classification=cls,
                    top_hypothesis_before=top_before,
                    top_hypothesis_after=top_before,
                    rationale="Duplicate or context-only observation not statistically integrated.",
                )
            )
            continue

        if group_counts[rec.overlap_group] > 1:
            cls = NecessityClass.INCONCLUSIVE
            counts[cls] += 1
            items.append(
                EvidenceNecessityItem(
                    evidence_id=rec.evidence_id,
                    target_feature_name=rec.target_feature_name,
                    overlap_group=rec.overlap_group,
                    classification=cls,
                    top_hypothesis_before=top_before,
                    rationale=(
                        f"Multiple records share correlated overlap_group {rec.overlap_group!r}; "
                        "individual removal cannot isolate independent necessity."
                    ),
                )
            )
            continue

        reduced_fv = _remove_feature(full_fv, rec.target_feature_name)
        red_resp = bayesian_engine.diagnose_feature_vector(reduced_fv)
        if red_resp.status != "OK" or not red_resp.posteriors:
            cls = NecessityClass.NECESSARY
            counts[cls] += 1
            items.append(
                EvidenceNecessityItem(
                    evidence_id=rec.evidence_id,
                    target_feature_name=rec.target_feature_name,
                    overlap_group=rec.overlap_group,
                    classification=cls,
                    top_hypothesis_before=top_before,
                    top_hypothesis_after=None,
                    top_hypothesis_changed=True,
                    decision_changed=True,
                    top_prob_delta=round(top_prob_before, 6),
                    rationale="Removing evidence drops coverage below minimum threshold (load-bearing).",
                )
            )
            continue

        p_after = {p.hypothesis_id: p.posterior_probability for p in red_resp.posteriors}
        top_after = red_resp.leading_hypothesis
        prob_after_for_top = p_after.get(top_before, 0.0) if top_before else 0.0
        prob_delta = top_prob_before - prob_after_for_top
        tvd = _tvd(p_full, p_after)
        kl = _kl(p_full, p_after)
        ent_delta = red_resp.posterior_entropy - ent_before

        top_changed = top_after != top_before
        dec_changed = (
            (top_prob_before >= cfg.posterior_accept_threshold)
            != (red_resp.leading_posterior >= cfg.posterior_accept_threshold)
        ) or top_changed

        if prob_delta <= cfg.contradictory_prob_delta_threshold and not top_changed:
            cls = NecessityClass.CONTRADICTORY
            rationale = f"Removing evidence increases P({top_before}) by {-prob_delta:.4f}."
        elif top_changed or dec_changed or prob_delta >= cfg.necessity_prob_delta_threshold or tvd >= cfg.necessity_tvd_threshold:
            cls = NecessityClass.NECESSARY
            rationale = (
                f"Load-bearing: top_changed={top_changed}, P({top_before}) delta={prob_delta:+.4f}, TVD={tvd:.4f}."
            )
        elif tvd >= cfg.contributing_tvd_threshold:
            cls = NecessityClass.CONTRIBUTING
            rationale = f"Modest diagnostic support: TVD={tvd:.4f}, P({top_before}) delta={prob_delta:+.4f}."
        elif tvd >= 1e-5:
            cls = NecessityClass.REDUNDANT
            rationale = f"Minimal impact below contributing tolerance: TVD={tvd:.6f}."
        else:
            cls = NecessityClass.IRRELEVANT
            rationale = f"Negligible impact on posterior distribution: TVD={tvd:.6f}."

        counts[cls] += 1
        items.append(
            EvidenceNecessityItem(
                evidence_id=rec.evidence_id,
                target_feature_name=rec.target_feature_name,
                overlap_group=rec.overlap_group,
                classification=cls,
                top_hypothesis_before=top_before,
                top_hypothesis_after=top_after,
                top_hypothesis_changed=top_changed,
                decision_changed=dec_changed,
                top_prob_delta=round(prob_delta, 6),
                total_variation_distance=round(tvd, 6),
                kl_divergence=round(kl, 6),
                entropy_delta=round(ent_delta, 6),
                rationale=rationale,
            )
        )

    return EvidenceNecessityResult(
        leading_hypothesis=top_before,
        items=items,
        necessary_count=counts[NecessityClass.NECESSARY],
        contributing_count=counts[NecessityClass.CONTRIBUTING],
        redundant_count=counts[NecessityClass.REDUNDANT],
        irrelevant_count=counts[NecessityClass.IRRELEVANT],
        contradictory_count=counts[NecessityClass.CONTRADICTORY],
        inconclusive_count=counts[NecessityClass.INCONCLUSIVE],
    )
