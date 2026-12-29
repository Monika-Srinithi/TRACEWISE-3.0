"""Part 1 — Remediation Tournament using frozen Phase 3 CRN twin and authoritative Phase 8 gates.

Evaluates multiple compatible catalogue interventions under identical baseline state,
identical matched random seeds, identical repetition count, and identical feature config.
Uses transparent Pareto dominance across benefit, side-effect risk, uncertainty, and cost.
"""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional, Sequence, Tuple

from pydantic import BaseModel, Field

from tracewise.counterfactual.baseline_runner import run_baseline
from tracewise.counterfactual.config import CounterfactualConfig, DEFAULT_CONFIG
from tracewise.counterfactual.counterfactual_analyzer import _FAULT_PRIMARY_METRICS, analyze_rehearsal
from tracewise.counterfactual.counterfactual_runtime import CounterfactualTwinRuntime
from tracewise.counterfactual.intervention_catalogue import INTERVENTION_BY_ID, INTERVENTION_CATALOGUE
from tracewise.counterfactual.intervention_executor import run_intervention
from tracewise.counterfactual.outcome_evaluator import evaluate_outcomes
from tracewise.counterfactual.safety_evaluator import evaluate_safety
from tracewise.counterfactual.schemas import InterventionDecision, SafetyVerdict
from tracewise.counterfactual.simulation_state import create_initial_state, parse_active_faults
from tracewise.remediation.catalogue_mapper import EXCLUDED_INTERVENTIONS


class TournamentCandidateResult(BaseModel):
    candidate_key: str
    intervention_id: str
    target_component: str
    parameters: Dict[str, float] = Field(default_factory=dict)
    resource_cost: float
    expected_benefit: float
    max_side_effect_risk: float
    uncertainty_width: float
    baseline_metrics: Dict[str, float] = Field(default_factory=dict)
    simulated_post_metrics: Dict[str, float] = Field(default_factory=dict)
    primary_metric_comparisons: List[Dict[str, Any]] = Field(default_factory=list)
    rehearsal_decision: str
    safety_verdict: str
    hard_violations: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    eligible: bool
    pareto_optimal: bool = False
    vetoed_by_safety: bool = False
    rejection_reason: Optional[str] = None


class TournamentResult(BaseModel):
    scenario_hypothesis: str
    simulation_version: str
    seed: int
    n_repetitions: int
    seeds: List[int] = Field(default_factory=list)
    status: Literal["RECOMMENDATION_SELECTED", "NO_RECOMMENDATION"]
    selected_candidate_key: Optional[str] = None
    selected_intervention_id: Optional[str] = None
    selected_parameters: Dict[str, float] = Field(default_factory=dict)
    pareto_frontier_keys: List[str] = Field(default_factory=list)
    candidates: List[TournamentCandidateResult] = Field(default_factory=list)
    selection_method: str = (
        "Pareto frontier over (maximize expected_benefit, minimize max_side_effect_risk, "
        "minimize uncertainty_width, minimize resource_cost) strictly after Phase 8 safety veto; "
        "deterministic tie-break: highest benefit, lowest risk, lowest cost, candidate_key."
    )
    rationale: str
    simulation_disclaimer: str = (
        "Tournament comparisons are derived from isolated steady-state Gaussian CRN simulation "
        "(cf-sim-v1.0). They do NOT execute live remediation or guarantee production performance."
    )


def build_compatible_candidates(hypothesis_id: str) -> List[Tuple[str, Dict[str, float]]]:
    """Enumerate real catalogue candidates compatible with hypothesis_id (no invented actions)."""
    candidates: List[Tuple[str, Dict[str, float]]] = []
    for item in INTERVENTION_CATALOGUE:
        if not item.simulation_supported:
            continue
        if hypothesis_id not in item.supported_hypotheses:
            continue
        if item.intervention_id == "INT_NEGATIVE_CONTROL_NOOP":
            candidates.append((item.intervention_id, dict(item.default_parameters)))
        elif item.intervention_id == "INT_AGGRESSIVE_BROKER_FLUSH":
            candidates.append((item.intervention_id, dict(item.default_parameters)))
        else:
            candidates.append((item.intervention_id, {"restore_fraction": 1.0}))
            if "restore_fraction" in item.parameter_bounds:
                lo, hi = item.parameter_bounds["restore_fraction"]
                if lo <= 0.5 <= hi:
                    candidates.append((item.intervention_id, {"restore_fraction": 0.5}))
    return candidates


def _candidate_key(intervention_id: str, parameters: Dict[str, float]) -> str:
    rf = parameters.get("restore_fraction")
    if rf is not None:
        return f"{intervention_id}@{rf:.1f}"
    return intervention_id


def _normal_means(runtime: CounterfactualTwinRuntime) -> Dict[str, float]:
    normal_fp = runtime.model.fingerprints.get("NORMAL")
    means: Dict[str, float] = {}
    if normal_fp is not None:
        for feat in runtime.feature_names:
            med = float(runtime.model.normal_medians.get(feat, 0.0))
            scale = float(runtime.model.normal_scales.get(feat, 1.0))
            means[feat] = med + float(normal_fp.mean.get(feat, 0.0)) * scale
    return means


def _dominates(a: TournamentCandidateResult, b: TournamentCandidateResult) -> bool:
    """Return True if candidate a Pareto-dominates b (better or equal on all, strictly better on >= 1)."""
    ge_benefit = a.expected_benefit >= b.expected_benefit - 1e-9
    le_risk = a.max_side_effect_risk <= b.max_side_effect_risk + 1e-9
    le_unc = a.uncertainty_width <= b.uncertainty_width + 1e-9
    le_cost = a.resource_cost <= b.resource_cost + 1e-9
    strictly_better = (
        a.expected_benefit > b.expected_benefit + 1e-9
        or a.max_side_effect_risk < b.max_side_effect_risk - 1e-9
        or a.uncertainty_width < b.uncertainty_width - 1e-9
        or a.resource_cost < b.resource_cost - 1e-9
    )
    return ge_benefit and le_risk and le_unc and le_cost and strictly_better


def run_remediation_tournament(
    *,
    scenario_hypothesis: Optional[str],
    diagnosis_status: str = "ACCEPTED_KNOWN_DIAGNOSIS",
    evidence_gate_decision: str = "VERIFIED_DIAGNOSIS",
    manifest_verified: bool = True,
    seed: int = 8801,
    n_repetitions: int = 10,
    candidate_specs: Optional[Sequence[Tuple[str, Dict[str, float]]]] = None,
    runtime: Optional[CounterfactualTwinRuntime] = None,
    config: CounterfactualConfig = DEFAULT_CONFIG,
) -> TournamentResult:
    """Evaluate all compatible interventions under identical baseline, seeds, and Phase 8 safety gates."""
    seeds = [int(seed) + i for i in range(max(n_repetitions, 0))]

    # Gate checks — fail closed to NO_RECOMMENDATION
    block_reasons: List[str] = []
    if diagnosis_status != "ACCEPTED_KNOWN_DIAGNOSIS":
        block_reasons.append(f"diagnosis_status={diagnosis_status!r} != 'ACCEPTED_KNOWN_DIAGNOSIS'")
    if evidence_gate_decision != "VERIFIED_DIAGNOSIS":
        block_reasons.append(f"evidence_gate_decision={evidence_gate_decision!r} != 'VERIFIED_DIAGNOSIS'")
    if not manifest_verified:
        block_reasons.append("Phase 7 manifest_verified is False")
    if not scenario_hypothesis or scenario_hypothesis == "NORMAL" or scenario_hypothesis.startswith("UNKNOWN::"):
        block_reasons.append(f"scenario_hypothesis={scenario_hypothesis!r} is ineligible")

    if block_reasons:
        return TournamentResult(
            scenario_hypothesis=str(scenario_hypothesis or "NONE"),
            simulation_version=config.simulation_version,
            seed=seed,
            n_repetitions=n_repetitions,
            seeds=seeds,
            status="NO_RECOMMENDATION",
            rationale="Tournament blocked by authoritative gates: " + "; ".join(block_reasons),
        )

    assert scenario_hypothesis is not None
    rt = runtime or CounterfactualTwinRuntime(config=config)
    norm_means = _normal_means(rt)
    baseline_state = create_initial_state(scenario_hypothesis)
    baseline_outcome = run_baseline(
        runtime=rt,
        baseline_state=baseline_state,
        base_seed=seed,
        n_repetitions=n_repetitions,
    )

    active_faults = parse_active_faults(scenario_hypothesis)
    primary_metrics = list(
        dict.fromkeys(m for f in active_faults for m in _FAULT_PRIMARY_METRICS.get(f, []))
    )
    specs = list(candidate_specs) if candidate_specs is not None else build_compatible_candidates(scenario_hypothesis)

    results: List[TournamentCandidateResult] = []
    for int_id, params in specs:
        defn = INTERVENTION_BY_ID.get(int_id)
        if defn is None:
            continue
        ckey = _candidate_key(int_id, params)
        _, cf_outcome = run_intervention(
            runtime=rt,
            baseline_state=baseline_state,
            intervention_id=int_id,
            parameters=params,
            base_seed=seed,
            n_repetitions=n_repetitions,
        )
        comps = evaluate_outcomes(baseline=baseline_outcome, intervention=cf_outcome, config=config)
        safety = evaluate_safety(
            comparisons=comps,
            n_repetitions=n_repetitions,
            config=config,
            normal_means=norm_means,
        )
        decision, rationale = analyze_rehearsal(
            comparisons=comps,
            safety=safety,
            scenario_hypothesis=scenario_hypothesis,
            intervention_id=int_id,
            config=config,
        )

        # Transparent, formula-based benefit, risk, and uncertainty metrics
        by_metric = {c.metric: c for c in comps}
        benefit_terms: List[float] = []
        unc_terms: List[float] = []
        prim_details: List[Dict[str, Any]] = []
        for pm in primary_metrics:
            c = by_metric.get(pm)
            if c is None:
                continue
            denom = max(abs(c.baseline_mean), abs(norm_means.get(pm, 1.0)), 1.0)
            signed_gain = c.absolute_change if c.direction == "higher_is_better" else -c.absolute_change
            benefit_terms.append(signed_gain / denom)
            unc_terms.append(abs(c.ci95_high - c.ci95_low) / (2.0 * denom))
            prim_details.append(c.model_dump())

        expected_benefit = round(sum(benefit_terms) / len(benefit_terms), 4) if benefit_terms else 0.0
        uncertainty_width = round(sum(unc_terms) / len(unc_terms), 4) if unc_terms else 0.0

        # Side-effect risk: worst normalized adverse deviation relative to normal+baseline safe envelope
        risk_ratios: List[float] = []
        for c in comps:
            if c.direction == "lower_is_better":
                ref = max(c.baseline_mean, norm_means.get(c.metric, c.baseline_mean))
                excess = max(0.0, c.intervention_mean - ref)
                limit = (
                    config.max_latency_regression_ms
                    if "latency" in c.metric
                    else config.max_error_rate_increase
                    if "rate" in c.metric
                    else config.max_backlog_regression
                    if "pending" in c.metric
                    else config.max_unhealthy_service_increase
                    if "unhealthy" in c.metric
                    else max(abs(ref), 1.0)
                )
            else:
                ref = min(c.baseline_mean, norm_means.get(c.metric, c.baseline_mean))
                excess = max(0.0, ref - c.intervention_mean)
                limit = config.max_throughput_drop_rps
            risk_ratios.append(excess / max(limit, 1e-6))
        max_side_effect_risk = round(max(risk_ratios) if risk_ratios else 0.0, 4)

        vetoed = safety.verdict == SafetyVerdict.UNSAFE_IN_SIMULATION or decision == InterventionDecision.UNSAFE_INTERVENTION
        excluded_reason = EXCLUDED_INTERVENTIONS.get(int_id)
        eligible = (
            decision == InterventionDecision.REHEARSAL_APPROVED
            and safety.verdict == SafetyVerdict.SAFE_IN_SIMULATION
            and excluded_reason is None
        )
        rejection_reason: Optional[str] = None
        if not eligible:
            if excluded_reason:
                rejection_reason = f"Excluded from recommendations: {excluded_reason}"
            else:
                rejection_reason = rationale

        results.append(
            TournamentCandidateResult(
                candidate_key=ckey,
                intervention_id=int_id,
                target_component=defn.target_component,
                parameters=dict(params),
                resource_cost=defn.resource_cost,
                expected_benefit=expected_benefit,
                max_side_effect_risk=max_side_effect_risk,
                uncertainty_width=uncertainty_width,
                baseline_metrics={k: round(v, 4) for k, v in baseline_outcome.mean_metrics.items()},
                simulated_post_metrics={k: round(v, 4) for k, v in cf_outcome.mean_metrics.items()},
                primary_metric_comparisons=prim_details,
                rehearsal_decision=decision.value,
                safety_verdict=safety.verdict.value,
                hard_violations=list(safety.hard_violations),
                warnings=list(safety.warnings),
                eligible=eligible,
                vetoed_by_safety=vetoed,
                rejection_reason=rejection_reason,
            )
        )

    # Compute Pareto frontier strictly over eligible (non-vetoed) candidates
    eligible_list = [r for r in results if r.eligible]
    for cand in eligible_list:
        dominated = any(_dominates(other, cand) for other in eligible_list if other.candidate_key != cand.candidate_key)
        cand.pareto_optimal = not dominated

    frontier = [r for r in eligible_list if r.pareto_optimal]
    frontier.sort(key=lambda r: (-r.expected_benefit, r.max_side_effect_risk, r.resource_cost, r.candidate_key))

    if not frontier:
        return TournamentResult(
            scenario_hypothesis=scenario_hypothesis,
            simulation_version=config.simulation_version,
            seed=seed,
            n_repetitions=n_repetitions,
            seeds=seeds,
            status="NO_RECOMMENDATION",
            candidates=results,
            rationale=(
                f"NO_RECOMMENDATION: 0 of {len(results)} evaluated candidate(s) passed "
                "Phase 8 efficacy and hard safety checks."
            ),
        )

    winner = frontier[0]
    return TournamentResult(
        scenario_hypothesis=scenario_hypothesis,
        simulation_version=config.simulation_version,
        seed=seed,
        n_repetitions=n_repetitions,
        seeds=seeds,
        status="RECOMMENDATION_SELECTED",
        selected_candidate_key=winner.candidate_key,
        selected_intervention_id=winner.intervention_id,
        selected_parameters=dict(winner.parameters),
        pareto_frontier_keys=[f.candidate_key for f in frontier],
        candidates=results,
        rationale=(
            f"Policy default {winner.candidate_key} chosen via deterministic tie-break "
            f"(benefit-first, then lowest risk, cost, key) from {len(frontier)} non-dominated "
            f"Pareto-optimal candidate(s) {[f.candidate_key for f in frontier]}: "
            f"benefit={winner.expected_benefit:.4f}, max_side_effect_risk={winner.max_side_effect_risk:.4f}, "
            f"uncertainty={winner.uncertainty_width:.4f}, cost={winner.resource_cost:.2f}. "
            f"No single Pareto-optimal option is universally superior; final choice belongs to the human reviewer. "
            f"Vetoed/rejected={len(results) - len(eligible_list)} candidate(s)."
        ),
    )
