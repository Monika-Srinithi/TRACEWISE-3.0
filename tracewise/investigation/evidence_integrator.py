"""Integrates validated observations into FeatureVector without double-counting."""

from __future__ import annotations

from typing import Tuple

from tracewise.investigation.schemas import EvidenceObservation
from tracewise.twin.fingerprint_model import MODEL_FEATURES
from tracewise.twin.schemas import FeatureVector


def integrate_observation(
    fv: FeatureVector,
    obs: EvidenceObservation,
) -> Tuple[FeatureVector, EvidenceObservation]:
    """Integrate genuinely new, non-overlapping observations into FeatureVector."""
    if obs.is_duplicate or obs.is_overlapping or obs.value is None:
        return fv, obs.model_copy(update={"statistically_integrated": False})

    new_vals = dict(fv.values)
    # Only update if feature was previously missing (prevents overwriting / double-counting)
    if new_vals.get(obs.target_feature_name) is not None:
        notes = list(obs.validation_notes) + [
            f"Feature {obs.target_feature_name!r} already populated; preserved as context only"
        ]
        return fv, obs.model_copy(update={"is_overlapping": True, "statistically_integrated": False, "validation_notes": notes})

    new_vals[obs.target_feature_name] = float(obs.value)
    missing = [k for k in MODEL_FEATURES if new_vals.get(k) is None]
    total = len(MODEL_FEATURES)
    coverage = round((total - len(missing)) / total, 4) if total else 0.0
    new_vals["missing_signal_fraction"] = round(1.0 - coverage, 4)

    updated_fv = fv.model_copy(
        update={
            "values": new_vals,
            "missing_features": missing,
            "coverage": coverage,
        }
    )
    return updated_fv, obs.model_copy(update={"statistically_integrated": True})
