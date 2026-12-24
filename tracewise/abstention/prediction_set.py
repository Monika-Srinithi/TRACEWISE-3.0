"""Conformal prediction set construction and cardinality classification."""

from __future__ import annotations

from typing import Dict, List, Literal, Tuple


def validate_significance_level(alpha: float) -> float:
    if not (0.0 < alpha < 1.0):
        raise ValueError(f"Significance level alpha must be in (0, 1), got {alpha}")
    return float(alpha)


def build_prediction_set(
    p_values: Dict[str, float],
    alpha: float,
) -> Tuple[List[str], Literal["EMPTY", "SINGLETON", "MULTIPLE"]]:
    """Include all hypotheses with conformal p-value > alpha, sorted by p-value desc."""
    validate_significance_level(alpha)
    included = [
        hyp_id
        for hyp_id, p_val in sorted(p_values.items(), key=lambda kv: (-kv[1], kv[0]))
        if p_val > alpha
    ]
    if len(included) == 0:
        return included, "EMPTY"
    if len(included) == 1:
        return included, "SINGLETON"
    return included, "MULTIPLE"
