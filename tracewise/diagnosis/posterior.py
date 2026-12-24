"""Numerically stable log-space Bayesian posterior calculation."""

from __future__ import annotations

import math
from typing import Dict, Tuple


def compute_posterior(
    log_likelihoods: Dict[str, float],
    priors: Dict[str, float],
) -> Tuple[Dict[str, float], float, float]:
    """Compute normalized P(H_i | E) in log space, plus entropy and top1-top2 margin."""
    if set(log_likelihoods.keys()) != set(priors.keys()):
        raise ValueError("Hypothesis keys in log_likelihoods and priors must match")

    log_unnorm: Dict[str, float] = {}
    finite_vals = []
    for h, ll in log_likelihoods.items():
        p = priors[h]
        if p <= 0.0:
            log_unnorm[h] = -math.inf
        else:
            val = float(ll) + math.log(p)
            log_unnorm[h] = val
            finite_vals.append(val)

    if not finite_vals:
        raise ValueError("All hypotheses have zero prior or non-finite log-likelihood")

    max_log = max(finite_vals)
    exp_terms = {
        h: (0.0 if math.isinf(v) and v < 0 else math.exp(v - max_log))
        for h, v in log_unnorm.items()
    }
    denom = sum(exp_terms.values())
    if denom <= 0.0 or math.isnan(denom) or math.isinf(denom):
        raise ValueError(f"Invalid normalization denominator: {denom}")

    posteriors = {h: val / denom for h, val in exp_terms.items()}

    # Validate probability axioms
    total = sum(posteriors.values())
    if abs(total - 1.0) > 1e-6:
        raise ValueError(f"Posterior normalization failed: sum={total}")
    for h, p in posteriors.items():
        if p < -1e-12 or p > 1.0 + 1e-12 or math.isnan(p):
            raise ValueError(f"Invalid posterior probability {p} for {h}")
        posteriors[h] = min(1.0, max(0.0, p))

    entropy = -sum(p * math.log(p) for p in posteriors.values() if p > 1e-15)
    sorted_p = sorted(posteriors.values(), reverse=True)
    margin = (sorted_p[0] - sorted_p[1]) if len(sorted_p) >= 2 else sorted_p[0]

    return posteriors, round(entropy, 6), round(margin, 6)
