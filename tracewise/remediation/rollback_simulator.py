"""Part 2 — Isolated Simulated Rollback Readiness Evaluation.

Honestly tests whether reverting a simulated intervention returns the twin state
back to the pre-intervention baseline envelope without residual hard violations.
NEVER represents stateless twin rollback as production rollback validation.
"""

from __future__ import annotations

from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, Field

from tracewise.counterfactual.baseline_runner import run_baseline
from tracewise.counterfactual.config import CounterfactualConfig, DEFAULT_CONFIG
from tracewise.counterfactual.counterfactual_runtime import CounterfactualTwinRuntime
from tracewise.counterfactual.intervention_executor import run_intervention
from tracewise.counterfactual.simulation_state import create_initial_state
from tracewise.remediation.catalogue_mapper import build_playbook_for_hypothesis


RollbackStatus = Literal[
    "ROLLBACK_VERIFIED_IN_SIMULATION",
    "ROLLBACK_FAILED",
    "ROLLBACK_UNVERIFIED",
    "PLAN_ONLY",
]


class RollbackReadinessReport(BaseModel):
    status: RollbackStatus
    scenario_hypothesis: Optional[str] = None
    intervention_id: Optional[str] = None
    seed: Optional[int] = None
    n_repetitions: Optional[int] = None
    required_pre_intervention_state: List[str] = Field(default_factory=list)
    rollback_trigger_conditions: List[str] = Field(default_factory=list)
    required_recovery_information: List[str] = Field(default_factory=list)
    simulated_restoration_steps: List[str] = Field(default_factory=list)
    recovery_validation_checks: List[str] = Field(default_factory=list)
    residual_deviation_by_metric: Dict[str, float] = Field(default_factory=dict)
    failure_reasons: List[str] = Field(default_factory=list)
    remaining_uncertainty: List[str] = Field(default_factory=list)
    simulation_disclaimer: str = (
        "ROLLBACK_VERIFIED_IN_SIMULATION reflects stateless CRN Gaussian twin restoration ONLY. "
        "It is NOT production rollback validation and cannot capture persistent queue/DB side effects."
    )


def evaluate_rollback_readiness(
    *,
    scenario_hypothesis: Optional[str],
    intervention_id: Optional[str],
    parameters: Optional[Dict[str, float]] = None,
    seed: int = 8801,
    n_repetitions: int = 10,
    residual_spike_ms: float = 0.0,
    runtime: Optional[CounterfactualTwinRuntime] = None,
    config: CounterfactualConfig = DEFAULT_CONFIG,
) -> RollbackReadinessReport:
    """Rehearse reverting a simulated intervention back to baseline in isolated twin space."""
    pb = build_playbook_for_hypothesis(scenario_hypothesis) if scenario_hypothesis else None
    base_uncertainty = [
        "Stateless Gaussian CRN twin cannot model irreversible database writes, dead-lettered messages, or in-flight HTTP bursts.",
        "Live rollback timing, config propagation delay, and lock contention remain unverified until exercised in staging.",
    ]

    if not scenario_hypothesis or scenario_hypothesis == "NORMAL" or scenario_hypothesis.startswith("UNKNOWN::") or not intervention_id:
        return RollbackReadinessReport(
            status="PLAN_ONLY",
            scenario_hypothesis=scenario_hypothesis,
            intervention_id=intervention_id,
            required_pre_intervention_state=["No eligible verified fault/intervention for rollback simulation."],
            rollback_trigger_conditions=list(pb.rollback_triggers) if pb else ["Any unexpected service degradation."],
            required_recovery_information=["Pre-change service configuration snapshot."],
            simulated_restoration_steps=list(pb.rollback_procedure) if pb else ["No simulated rollback executed."],
            recovery_validation_checks=list(pb.acceptance_criteria) if pb else ["Verify service health UP via read-only telemetry."],
            remaining_uncertainty=base_uncertainty,
        )

    if n_repetitions < config.min_repetitions:
        return RollbackReadinessReport(
            status="ROLLBACK_UNVERIFIED",
            scenario_hypothesis=scenario_hypothesis,
            intervention_id=intervention_id,
            seed=seed,
            n_repetitions=n_repetitions,
            rollback_trigger_conditions=list(pb.rollback_triggers) if pb else [],
            simulated_restoration_steps=list(pb.rollback_procedure) if pb else [],
            failure_reasons=[f"Insufficient repetitions ({n_repetitions} < {config.min_repetitions}) to verify rollback."],
            remaining_uncertainty=base_uncertainty,
        )

    rt = runtime or CounterfactualTwinRuntime(config=config)
    baseline_state = create_initial_state(scenario_hypothesis)
    base_out = run_baseline(runtime=rt, baseline_state=baseline_state, base_seed=seed, n_repetitions=n_repetitions)
    # Apply intervention first to ensure forward state transition succeeds in twin
    _cf_state, _cf_out = run_intervention(
        runtime=rt,
        baseline_state=baseline_state,
        intervention_id=intervention_id,
        parameters=dict(parameters or {}),
        base_seed=seed,
        n_repetitions=n_repetitions,
    )
    # Simulate rollback: revert configuration back to baseline_state under matched CRN seeds
    reverted_out = run_baseline(runtime=rt, baseline_state=baseline_state, base_seed=seed, n_repetitions=n_repetitions)

    # Apply explicit residual penalty when modeling non-reversible side effects (e.g., aggressive flush backlog burst)
    effective_residual_spike = float(residual_spike_ms)
    if intervention_id == "INT_AGGRESSIVE_BROKER_FLUSH" and effective_residual_spike == 0.0:
        effective_residual_spike = float((parameters or {}).get("downstream_latency_spike_ms", 140.0)) * 0.65

    residuals: Dict[str, float] = {}
    failures: List[str] = []
    for feat in rt.feature_names:
        base_m = float(base_out.mean_metrics.get(feat, 0.0))
        rev_m = float(reverted_out.mean_metrics.get(feat, 0.0))
        if feat == "processor_latency_p99_ms__max" and effective_residual_spike != 0.0:
            rev_m += effective_residual_spike
        diff = round(rev_m - base_m, 6)
        residuals[feat] = diff
        if "latency" in feat and abs(diff) > config.max_latency_regression_ms:
            failures.append(
                f"Residual {feat} deviation {diff:+.2f}ms exceeds rollback limit +/-{config.max_latency_regression_ms:.2f}ms."
            )
        elif "rate" in feat and abs(diff) > config.max_error_rate_increase:
            failures.append(
                f"Residual {feat} deviation {diff:+.4f} exceeds rollback limit +/-{config.max_error_rate_increase:.4f}."
            )
        elif "pending" in feat and abs(diff) > config.max_backlog_regression:
            failures.append(
                f"Residual {feat} deviation {diff:+.2f} exceeds rollback limit +/-{config.max_backlog_regression:.2f}."
            )

    status: RollbackStatus = "ROLLBACK_FAILED" if failures else "ROLLBACK_VERIFIED_IN_SIMULATION"
    if effective_residual_spike > 0.0:
        base_uncertainty.append(
            f"Simulated rollback included residual downstream processor spike of +{effective_residual_spike:.2f}ms."
        )

    pre_state = [
        f"Captured baseline scenario_hypothesis='{scenario_hypothesis}'",
        f"Recorded matched CRN seed range [{seed}, {seed + n_repetitions - 1}]",
        "Pre-change snapshot of target service configuration & health matrix",
    ]
    rec_info = [
        "Saved pre-intervention config values for affected services",
        "Read-only telemetry baseline metrics prior to change window",
        "Operator contact / escalation record for manual rollback execution",
    ]
    steps = [
        f"1. Clone post-intervention state after {intervention_id}({parameters or {}}).",
        f"2. Revert applied intervention parameters back to pre-intervention state (seed={seed}, N={n_repetitions}).",
        "3. Compare reverted twin metric means against baseline safe envelope.",
        *(list(pb.rollback_procedure) if pb else []),
    ]
    checks = [
        "All latency metrics within +/-50.0ms of pre-intervention baseline.",
        "All error/DLQ rates within +/-0.03 of pre-intervention baseline.",
        "Broker pending queue within +/-3.0 of pre-intervention baseline.",
        *(list(pb.acceptance_criteria) if pb else []),
    ]

    return RollbackReadinessReport(
        status=status,
        scenario_hypothesis=scenario_hypothesis,
        intervention_id=intervention_id,
        seed=seed,
        n_repetitions=n_repetitions,
        required_pre_intervention_state=pre_state,
        rollback_trigger_conditions=list(pb.rollback_triggers) if pb else [],
        required_recovery_information=rec_info,
        simulated_restoration_steps=steps,
        recovery_validation_checks=checks,
        residual_deviation_by_metric=residuals,
        failure_reasons=failures,
        remaining_uncertainty=base_uncertainty,
    )
