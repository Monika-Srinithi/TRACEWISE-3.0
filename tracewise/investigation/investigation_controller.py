"""Active investigation loop controller integrating Phase 4 Bayes + Phase 5 Conformal Gate."""

from __future__ import annotations

from typing import Dict, List, Literal, Optional, Set, Tuple

from tracewise.abstention.abstention_gate import VerifiedDiagnosisGate
from tracewise.abstention.schemas import DecisionStatus, VerifiedDiagnosisResponse
from tracewise.investigation.config import InvestigationConfig
from tracewise.investigation.connector_interface import (
    ReadOnlyConnectorError,
    ReadOnlyConnectorInterface,
)
from tracewise.investigation.evidence_integrator import integrate_observation
from tracewise.investigation.information_gain import shannon_entropy
from tracewise.investigation.investigation_planner import InvestigationPlanner
from tracewise.investigation.observation_validator import validate_observation
from tracewise.investigation.query_catalogue import QUERY_BY_ID
from tracewise.investigation.schemas import (
    InvestigationResult,
    InvestigationStepRecord,
)
from tracewise.twin.fingerprint_model import MODEL_FEATURES
from tracewise.twin.schemas import FeatureVector


def _initial_overlap_groups(fv: FeatureVector) -> Set[str]:
    groups: Set[str] = set()
    for q in QUERY_BY_ID.values():
        if fv.values.get(q.target_feature_name) is not None and q.target_feature_name in MODEL_FEATURES:
            groups.add(q.overlap_group)
    return groups


class InvestigationController:
    """Executes bounded, cost-aware, read-only active investigation."""

    def __init__(
        self,
        *,
        gate: VerifiedDiagnosisGate,
        planner: InvestigationPlanner,
        connector: ReadOnlyConnectorInterface,
        config: Optional[InvestigationConfig] = None,
    ) -> None:
        self.gate = gate
        self.planner = planner
        self.connector = connector
        self.cfg = config or InvestigationConfig()

    def run_investigation(
        self,
        initial_fv: FeatureVector,
        *,
        selection_policy: Literal["cost_aware_ig", "ig_only", "fixed_priority", "random"] = "cost_aware_ig",
        max_steps: Optional[int] = None,
        total_cost_budget: Optional[float] = None,
        significance_level: Optional[float] = None,
        seed: int = 42,
    ) -> InvestigationResult:
        alpha = significance_level if significance_level is not None else self.cfg.significance_level
        steps_limit = max_steps if max_steps is not None else self.cfg.max_steps
        remaining_budget = total_cost_budget if total_cost_budget is not None else self.cfg.total_cost_budget

        fv = initial_fv.model_copy(deep=True)
        resp: VerifiedDiagnosisResponse = self.gate.diagnose_feature_vector(
            fv, significance_level=alpha
        )
        initial_status = resp.decision_status
        post_map = {p.hypothesis_id: p.posterior_probability for p in resp.bayesian_posteriors}
        initial_entropy = shannon_entropy(post_map) if post_map else 0.0
        cur_entropy = initial_entropy

        if initial_status in (
            DecisionStatus.ACCEPTED_KNOWN_DIAGNOSIS,
            DecisionStatus.NORMAL_OPERATION,
        ):
            return InvestigationResult(
                planner_version=self.cfg.planner_version,
                selection_policy=selection_policy,
                initial_status=initial_status,
                final_status=initial_status,
                accepted_hypothesis=resp.accepted_hypothesis,
                initial_entropy=round(initial_entropy, 6),
                final_entropy=round(cur_entropy, 6),
                queries_executed=0,
                total_cost=0.0,
                total_latency_ms=0.0,
                duplicate_count=0,
                overlap_count=0,
                stop_reason="Initial diagnosis already sufficiently supported; no investigation needed.",
                steps=[],
                final_verified_response=resp,
            )

        executed_ids: Set[str] = set()
        observed_groups = _initial_overlap_groups(fv)
        seen_keys: Set[Tuple[str, str | None, str | None]] = set()
        unavailable_services: Set[str] = set()

        steps: List[InvestigationStepRecord] = []
        total_cost = 0.0
        total_lat = 0.0
        dup_count = 0
        ovl_count = 0
        stop_reason = "Max steps reached."

        for step_idx in range(1, steps_limit + 1):
            # If initial status was INSUFFICIENT_EVIDENCE (empty posteriors), use uniform fallback for planning
            if not post_map:
                from tracewise.diagnosis.priors import build_priors
                post_map = build_priors("uniform")
                cur_entropy = shannon_entropy(post_map)

            ranked = self.planner.plan_next(
                posteriors=post_map,
                executed_query_ids=executed_ids,
                observed_overlap_groups=observed_groups,
                remaining_budget=remaining_budget,
                selection_policy=selection_policy,
                unavailable_services=unavailable_services,
                seed=seed + step_idx,
            )
            feasible = [r for r in ranked if r.feasible]
            if not feasible:
                stop_reason = "No feasible queries remaining within budget/overlap constraints."
                break

            chosen = feasible[0]
            if (
                selection_policy in ("cost_aware_ig", "ig_only")
                and chosen.expected_information_gain < self.cfg.min_eig_threshold
                and resp.decision_status != DecisionStatus.INSUFFICIENT_EVIDENCE
            ):
                stop_reason = (
                    f"Best query {chosen.query_id} EIG={chosen.expected_information_gain:.4f} "
                    f"below threshold {self.cfg.min_eig_threshold:.4f}."
                )
                break

            q_def = QUERY_BY_ID[chosen.query_id]
            executed_ids.add(q_def.query_id)

            try:
                raw_obs, lat_ms = self.connector.execute_query(
                    q_def, timeout_sec=self.cfg.max_query_latency_ms / 1000.0
                )
            except ReadOnlyConnectorError:
                unavailable_services.add(q_def.target_service)
                continue

            total_cost += q_def.expected_cost
            remaining_budget -= q_def.expected_cost
            total_lat += lat_ms

            val_obs = validate_observation(
                raw_obs,
                seen_keys=seen_keys,
                observed_overlap_groups=observed_groups,
                max_age_sec=self.cfg.max_observation_age_sec,
            )
            seen_keys.add((val_obs.query_id, val_obs.window_start, val_obs.window_end))
            if val_obs.is_duplicate:
                dup_count += 1
            if val_obs.is_overlapping:
                ovl_count += 1

            fv, final_obs = integrate_observation(fv, val_obs)
            if final_obs.statistically_integrated:
                observed_groups.add(final_obs.overlap_group)

            resp = self.gate.diagnose_feature_vector(fv, significance_level=alpha)
            new_post_map = {p.hypothesis_id: p.posterior_probability for p in resp.bayesian_posteriors}
            new_entropy = shannon_entropy(new_post_map) if new_post_map else cur_entropy
            actual_red = round(cur_entropy - new_entropy, 6)
            cur_entropy = new_entropy
            post_map = new_post_map

            steps.append(
                InvestigationStepRecord(
                    step_index=step_idx,
                    selected_query_id=q_def.query_id,
                    predicted_eig=chosen.expected_information_gain,
                    actual_entropy_reduction=actual_red,
                    query_latency_ms=lat_ms,
                    query_cost=q_def.expected_cost,
                    observation=final_obs,
                    updated_decision_status=resp.decision_status,
                    updated_leading_hypothesis=resp.leading_bayesian_hypothesis,
                    updated_leading_posterior=resp.leading_bayesian_posterior,
                    updated_prediction_set_size=resp.prediction_set_size,
                )
            )

            if resp.decision_status in (
                DecisionStatus.ACCEPTED_KNOWN_DIAGNOSIS,
                DecisionStatus.NORMAL_OPERATION,
            ):
                stop_reason = f"Accepted {resp.accepted_hypothesis} at step {step_idx}."
                break
        else:
            stop_reason = f"Reached max_steps={steps_limit}."

        return InvestigationResult(
            planner_version=self.cfg.planner_version,
            selection_policy=selection_policy,
            initial_status=initial_status,
            final_status=resp.decision_status,
            accepted_hypothesis=resp.accepted_hypothesis,
            initial_entropy=round(initial_entropy, 6),
            final_entropy=round(cur_entropy, 6),
            queries_executed=len(steps),
            total_cost=round(total_cost, 4),
            total_latency_ms=round(total_lat, 3),
            duplicate_count=dup_count,
            overlap_count=ovl_count,
            conformal_guarantee_preserved=(len(steps) == 0),
            stop_reason=stop_reason,
            steps=steps,
            final_verified_response=resp,
        )
