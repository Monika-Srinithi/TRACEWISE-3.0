"""Prior probability modeling and validation over the 16-hypothesis space."""

from __future__ import annotations

import math
from typing import Dict, Optional

from tracewise.twin.config import ALL_HYPOTHESES, SINGLE_FAULTS


def validate_priors(priors: Dict[str, float]) -> Dict[str, float]:
    """Validate that priors cover all 16 hypotheses, are non-negative, and sum to 1."""
    expected = set(ALL_HYPOTHESES)
    provided = set(priors.keys())
    if provided != expected:
        missing = sorted(expected - provided)
        extra = sorted(provided - expected)
        raise ValueError(f"Prior keys mismatch. Missing={missing}, Extra={extra}")

    cleaned: Dict[str, float] = {}
    for k, v in priors.items():
        fv = float(v)
        if math.isnan(fv) or math.isinf(fv) or fv < 0.0:
            raise ValueError(f"Invalid prior probability for {k}: {v}")
        cleaned[k] = fv

    total = sum(cleaned.values())
    if abs(total - 1.0) > 1e-6:
        raise ValueError(f"Priors must sum to 1.0 (got {total:.8f})")
    return cleaned


def build_priors(
    scheme: str = "uniform",
    custom_priors: Optional[Dict[str, float]] = None,
) -> Dict[str, float]:
    """Construct and validate a prior distribution over all 16 hypotheses."""
    if scheme == "uniform":
        p = 1.0 / len(ALL_HYPOTHESES)
        return validate_priors({h: p for h in ALL_HYPOTHESES})

    if scheme == "operational":
        # Independently specified operational prior:
        # NORMAL=0.25, each of 5 single faults=0.10 (0.50 total), each of 10 pairs=0.025 (0.25 total)
        priors: Dict[str, float] = {}
        for h in ALL_HYPOTHESES:
            if h == "NORMAL":
                priors[h] = 0.25
            elif h in SINGLE_FAULTS:
                priors[h] = 0.10
            else:
                priors[h] = 0.025
        return validate_priors(priors)

    if scheme == "custom":
        if custom_priors is None:
            raise ValueError("custom_priors must be provided when scheme='custom'")
        return validate_priors(custom_priors)

    raise ValueError(f"Unsupported prior scheme: {scheme!r}")
