"""Isolated counterfactual simulation runtime backed by Phase 3 learned twin fingerprints.

Strictly isolated from live Phase 1 services, Phase 2 fault_injector, and ground_truth.db.
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

import numpy as np

from tracewise.counterfactual.config import CounterfactualConfig, DEFAULT_CONFIG
from tracewise.counterfactual.schemas import SimulationState
from tracewise.twin.fingerprint_model import TwinFingerprintModel

_INTERVENTION_TARGET_FAULTS: Dict[str, Set[str]] = {
    "INT_RESTORE_PRODUCER_RATE": {"producer_slowdown"},
    "INT_INCREASE_BROKER_DRAIN": {"broker_backlog"},
    "INT_AGGRESSIVE_BROKER_FLUSH": {"broker_backlog"},
    "INT_RESTORE_CONSUMER_INTERVAL": {"consumer_slowdown"},
    "INT_RESTORE_SCHEMA_CONFIG": {"schema_corruption"},
    "INT_RESTORE_PROCESSOR_CAPACITY": {"processor_slowdown"},
}

_RATE_METRICS = {
    "validator_error_rate__mean",
    "validator_invalid_rate",
    "broker_dead_letter_rate",
}


class CounterfactualTwinRuntime:
    """Deterministic twin-distribution sampler using Common Random Numbers (CRN)."""

    def __init__(
        self,
        model: Optional[TwinFingerprintModel] = None,
        config: CounterfactualConfig = DEFAULT_CONFIG,
    ) -> None:
        self.config = config
        if model is None:
            model_path = Path(config.model_path)
            if not model_path.exists():
                raise FileNotFoundError(f"Frozen Phase 3 twin model not found at: {model_path}")
            self.model = TwinFingerprintModel.load(model_path)
        else:
            self.model = model

        self.feature_names: List[str] = list(self.model.feature_names)
        self._factors: Dict[str, Tuple[np.ndarray, np.ndarray]] = {}
        self._precompute_factors()

    def _precompute_factors(self) -> None:
        """Precompute mean vectors and symmetric PSD covariance square-roots in z-space."""
        for hyp_id, fp in self.model.fingerprints.items():
            mu = np.array([float(fp.mean[f]) for f in self.feature_names], dtype=float)
            cov = np.array(fp.cov_matrix, dtype=float)
            cov = 0.5 * (cov + cov.T)
            eigvals, eigvecs = np.linalg.eigh(cov)
            eigvals = np.maximum(eigvals, 1e-9)
            sqrt_cov = eigvecs @ np.diag(np.sqrt(eigvals))
            self._factors[hyp_id] = (mu, sqrt_cov)

    def _resolve_target_distribution(self, state: SimulationState) -> Tuple[str, float]:
        """Return (target_hypothesis, blend_fraction_toward_target)."""
        if state.is_baseline or not state.applied_intervention_id:
            return state.scenario_hypothesis, 0.0
        if state.applied_intervention_id == "INT_NEGATIVE_CONTROL_NOOP":
            return state.scenario_hypothesis, 0.0

        restore_fraction = float(state.intervention_parameters.get("restore_fraction", 1.0))
        if restore_fraction <= 0.0:
            return state.scenario_hypothesis, 0.0

        if state.applied_intervention_id == "INT_MULTI_COMPONENT_FIX":
            addressed = set(state.active_faults)
        else:
            addressed = _INTERVENTION_TARGET_FAULTS.get(state.applied_intervention_id, set())

        remaining = [f for f in state.active_faults if f not in addressed]
        if len(remaining) == len(state.active_faults):
            # Wrong-target intervention: does not address any active fault
            return state.scenario_hypothesis, 0.0
        if len(remaining) == 0:
            return "NORMAL", restore_fraction
        # Partial fix on a pair fault: transitions toward the remaining single fault
        return remaining[0], restore_fraction

    def simulate_repetition(self, state: SimulationState, seed: int) -> Dict[str, float]:
        """Simulate one repetition in standardized space and map back to physical metrics."""
        if state.scenario_hypothesis not in self._factors:
            raise ValueError(f"Unknown scenario hypothesis in twin model: {state.scenario_hypothesis}")

        rng = np.random.default_rng(int(seed))
        eps = rng.standard_normal(len(self.feature_names))

        mu_scen, l_scen = self._factors[state.scenario_hypothesis]
        z_scen = mu_scen + l_scen @ eps

        target_hyp, blend = self._resolve_target_distribution(state)
        if blend > 0.0 and target_hyp != state.scenario_hypothesis:
            mu_tgt, l_tgt = self._factors[target_hyp]
            z_tgt = mu_tgt + l_tgt @ eps
            z = (1.0 - blend) * z_scen + blend * z_tgt
        else:
            z = z_scen

        metrics: Dict[str, float] = {}
        for idx, feat in enumerate(self.feature_names):
            med = float(self.model.normal_medians.get(feat, 0.0))
            scale = float(self.model.normal_scales.get(feat, 1.0))
            val = med + float(z[idx]) * scale
            if feat in _RATE_METRICS:
                val = float(np.clip(val, 0.0, 1.0))
            elif feat != "broker_pending_count__slope":
                val = max(0.0, val)
            metrics[feat] = round(val, 6)

        # Simulate documented side-effect mechanism for aggressive unthrottled flush
        if not state.is_baseline and state.applied_intervention_id == "INT_AGGRESSIVE_BROKER_FLUSH":
            spike_ms = float(state.intervention_parameters.get("downstream_latency_spike_ms", 140.0))
            metrics["processor_latency_p99_ms__max"] = round(
                metrics["processor_latency_p99_ms__max"] + spike_ms, 6
            )
            cons_lat = max(metrics.get("consumer_latency_p99_ms__max", 1.0), 1.0)
            metrics["processor_to_consumer_latency_ratio"] = round(
                metrics["processor_latency_p99_ms__max"] / cons_lat, 6
            )

        return metrics
