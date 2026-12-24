"""Shannon entropy and Expected Information Gain (EIG) using Phase 3 learned distributions."""

from __future__ import annotations

import math
from typing import Dict, List

import numpy as np
from scipy.stats import norm

from tracewise.investigation.schemas import QueryDefinition
from tracewise.twin.fingerprint_model import TwinFingerprintModel


def shannon_entropy(probs: Dict[str, float]) -> float:
    """Compute Shannon entropy H(P) in nats."""
    return float(-sum(p * math.log(p) for p in probs.values() if p > 1e-15))


def _discretized_likelihoods(
    model: TwinFingerprintModel,
    feature_name: str,
    hypotheses: List[str],
    n_bins: int = 15,
) -> Dict[str, List[float]]:
    """Compute valid discrete bin likelihoods P(o_k | H, Q) from learned Gaussian marginals.

    Uses the learned Phase 3 fingerprint mean and std (floored by 0.25 * normal_scale)
    and integrates the Gaussian CDF over n_bins spanning all surviving hypotheses.
    """
    means = []
    stds = []
    for h in hypotheses:
        fp = model.fingerprints[h]
        mu = fp.mean[feature_name]
        sd = max(fp.std[feature_name], model.normal_scales[feature_name] * 0.25, 1e-3)
        means.append(mu)
        stds.append(sd)

    lo = min(m - 3.0 * s for m, s in zip(means, stds))
    hi = max(m + 3.0 * s for m, s in zip(means, stds))
    if hi <= lo:
        hi = lo + 1.0

    interior_edges = np.linspace(lo, hi, n_bins - 1)
    edges = np.concatenate(([-np.inf], interior_edges, [np.inf]))

    out: Dict[str, List[float]] = {}
    for h, mu, sd in zip(hypotheses, means, stds):
        cdfs = norm.cdf(edges, loc=mu, scale=sd)
        probs = np.maximum(np.diff(cdfs), 1e-12)
        probs = probs / np.sum(probs)
        out[h] = probs.tolist()
    return out


def estimate_expected_information_gain(
    *,
    posteriors: Dict[str, float],
    query: QueryDefinition,
    model: TwinFingerprintModel,
    n_bins: int = 15,
) -> float:
    """Estimate IG(Q) = H(H | E) - E_o[H(H | E, o)] in nats."""
    hypotheses = list(posteriors.keys())
    h_prior = shannon_entropy(posteriors)
    if h_prior <= 1e-9:
        return 0.0

    lik_by_hyp = _discretized_likelihoods(model, query.target_feature_name, hypotheses, n_bins=n_bins)

    expected_post_entropy = 0.0
    for k in range(n_bins):
        # P(o_k | E, Q) = sum_H P(H | E) * P(o_k | H, Q)
        p_ok = sum(posteriors[h] * lik_by_hyp[h][k] for h in hypotheses)
        if p_ok <= 1e-15:
            continue
        post_given_ok = {
            h: (posteriors[h] * lik_by_hyp[h][k]) / p_ok for h in hypotheses
        }
        expected_post_entropy += p_ok * shannon_entropy(post_given_ok)

    eig = max(0.0, h_prior - expected_post_entropy)
    return round(eig, 6)
