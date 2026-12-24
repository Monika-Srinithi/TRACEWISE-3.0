"""Class-conditional finite-sample conformal p-value calculation."""

from __future__ import annotations

from typing import Dict, List


def compute_conformal_p_value(
    test_score: float,
    calibration_scores: List[float],
    *,
    tie_mode: str = "conservative",
) -> float:
    """Compute finite-sample conformal p-value with +1 correction.

    Conservative (deterministic, valid finite-sample guarantee):
        p = (1 + |{i : s_i >= s_test}|) / (n + 1)
    """
    n = len(calibration_scores)
    if n == 0:
        raise ValueError("Calibration scores for hypothesis cannot be empty")

    if tie_mode == "conservative":
        count_ge = sum(1 for s in calibration_scores if s >= test_score)
        return round((1.0 + count_ge) / (n + 1.0), 6)

    if tie_mode == "midpoint":
        count_gt = sum(1 for s in calibration_scores if s > test_score)
        count_eq = sum(1 for s in calibration_scores if s == test_score)
        return round((1.0 + count_gt + 0.5 * count_eq) / (n + 1.0), 6)

    raise ValueError(f"Unsupported tie_mode: {tie_mode!r}")


def compute_all_p_values(
    test_scores: Dict[str, float],
    scores_by_hypothesis: Dict[str, List[float]],
    *,
    tie_mode: str = "conservative",
) -> Dict[str, float]:
    """Compute class-conditional conformal p-values for every hypothesis."""
    return {
        hyp_id: compute_conformal_p_value(
            test_scores[hyp_id],
            scores_by_hypothesis[hyp_id],
            tie_mode=tie_mode,
        )
        for hyp_id in scores_by_hypothesis
    }
