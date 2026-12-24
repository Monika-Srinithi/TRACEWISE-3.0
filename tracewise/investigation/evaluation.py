"""Controlled evaluation comparing Passive, Random, Fixed-Priority, IG, and Cost-Aware IG."""

from __future__ import annotations

import random
from collections import defaultdict
from typing import Any, Dict, List

import numpy as np
from scipy.stats import spearmanr

from tracewise.abstention.abstention_gate import VerifiedDiagnosisGate
from tracewise.abstention.schemas import DecisionStatus
from tracewise.investigation.config import InvestigationConfig
from tracewise.investigation.investigation_controller import InvestigationController
from tracewise.investigation.investigation_planner import InvestigationPlanner
from tracewise.investigation.read_only_connectors import ReplayReadOnlyConnector
from tracewise.twin.feature_extractor import FeatureExtractor
from tracewise.twin.fingerprint_model import MODEL_FEATURES, TwinFingerprintModel
from tracewise.twin.schemas import ExperimentTelemetryRecord, FeatureVector


def make_partial_initial_fv(
    full_fv: FeatureVector,
    *,
    keep_features: Tuple_str = (
        "producer_gen_rate",
        "broker_pending_count__mean",
        "validator_error_rate__mean",
    ),
) -> FeatureVector:
    """Create a partial initial observation (simulating an incident trigger with 2 initial signals)."""
    new_vals = {k: (full_fv.values.get(k) if k in keep_features else None) for k in MODEL_FEATURES}
    missing = [k for k in MODEL_FEATURES if new_vals.get(k) is None]
    cov = round((len(MODEL_FEATURES) - len(missing)) / len(MODEL_FEATURES), 4)
    new_vals["missing_signal_fraction"] = round(1.0 - cov, 4)
    return full_fv.model_copy(
        update={
            "values": new_vals,
            "missing_features": missing,
            "coverage": cov,
        }
    )


Tuple_str = tuple[str, ...]


def evaluate_investigation_policies(
    *,
    model: TwinFingerprintModel,
    gate: VerifiedDiagnosisGate,
    known_eval: List[ExperimentTelemetryRecord],
    unknown_eval: List[ExperimentTelemetryRecord],
    config: InvestigationConfig | None = None,
) -> Dict[str, Any]:
    """Compare all 5 policies on identical partial-telemetry known & unknown cohorts."""
    cfg = config or InvestigationConfig()
    fe = FeatureExtractor(feature_version=model.feature_version, sample_interval_sec=cfg.sample_interval_sec)
    planner = InvestigationPlanner(model, config=cfg)

    known_full_fvs = [fe.extract(r.samples, normal_medians=model.normal_medians) for r in known_eval]
    known_init_fvs = [make_partial_initial_fv(fv) for fv in known_full_fvs]
    unk_full_fvs = [fe.extract(r.samples, normal_medians=model.normal_medians) for r in unknown_eval]
    unk_init_fvs = [make_partial_initial_fv(fv) for fv in unk_full_fvs]

    policies = ["passive", "random", "fixed_priority", "ig_only", "cost_aware_ig"]
    results: Dict[str, Any] = {}

    for pol in policies:
        k_accepted = 0
        k_correct = 0
        k_ambig = 0
        k_unk = 0
        k_queries: List[int] = []
        k_costs: List[float] = []
        k_lats: List[float] = []
        k_ent_red: List[float] = []
        pred_eigs: List[float] = []
        act_eigs: List[float] = []
        dup_total = 0
        ovl_total = 0

        for idx, (rec, full_fv, init_fv) in enumerate(zip(known_eval, known_full_fvs, known_init_fvs)):
            if pol == "passive":
                resp = gate.diagnose_feature_vector(init_fv, significance_level=cfg.significance_level)
                k_queries.append(0)
                k_costs.append(0.0)
                k_lats.append(0.0)
                k_ent_red.append(0.0)
                final_status = resp.decision_status
                acc_hyp = resp.accepted_hypothesis
            else:
                conn = ReplayReadOnlyConnector(full_fv)
                ctrl = InvestigationController(gate=gate, planner=planner, connector=conn, config=cfg)
                res = ctrl.run_investigation(init_fv, selection_policy=pol, seed=7000 + idx)  # type: ignore[arg-type]
                k_queries.append(res.queries_executed)
                k_costs.append(res.total_cost)
                k_lats.append(res.total_latency_ms)
                k_ent_red.append(res.initial_entropy - res.final_entropy)
                dup_total += res.duplicate_count
                ovl_total += res.overlap_count
                for st in res.steps:
                    pred_eigs.append(st.predicted_eig)
                    act_eigs.append(st.actual_entropy_reduction)
                final_status = res.final_status
                acc_hyp = res.accepted_hypothesis

            if final_status in (DecisionStatus.ACCEPTED_KNOWN_DIAGNOSIS, DecisionStatus.NORMAL_OPERATION):
                k_accepted += 1
                if acc_hyp == rec.hypothesis_id:
                    k_correct += 1
            elif final_status == DecisionStatus.AMBIGUOUS_DIAGNOSIS:
                k_ambig += 1
            elif final_status == DecisionStatus.UNKNOWN_OR_OUT_OF_MODEL:
                k_unk += 1

        # Unknown-fault preservation check
        u_false_accept = 0
        u_strict_unk = 0
        u_abstained = 0
        for idx, (rec, full_fv, init_fv) in enumerate(zip(unknown_eval, unk_full_fvs, unk_init_fvs)):
            if pol == "passive":
                resp = gate.diagnose_feature_vector(init_fv, significance_level=cfg.significance_level)
                u_status = resp.decision_status
            else:
                conn = ReplayReadOnlyConnector(full_fv)
                ctrl = InvestigationController(gate=gate, planner=planner, connector=conn, config=cfg)
                res = ctrl.run_investigation(init_fv, selection_policy=pol, seed=8000 + idx)  # type: ignore[arg-type]
                u_status = res.final_status

            if u_status in (DecisionStatus.ACCEPTED_KNOWN_DIAGNOSIS, DecisionStatus.NORMAL_OPERATION):
                u_false_accept += 1
            else:
                u_abstained += 1
                if u_status == DecisionStatus.UNKNOWN_OR_OUT_OF_MODEL:
                    u_strict_unk += 1

        eig_corr = 0.0
        eig_mae = 0.0
        if len(pred_eigs) >= 3:
            sp = spearmanr(pred_eigs, act_eigs).statistic
            eig_corr = round(float(sp) if not np.isnan(sp) else 0.0, 4)
            eig_mae = round(float(np.mean(np.abs(np.array(pred_eigs) - np.array(act_eigs)))), 4)

        n_k = len(known_eval)
        n_u = len(unknown_eval)
        sel_risk = round((k_accepted - k_correct) / k_accepted, 4) if k_accepted > 0 else 0.0
        mean_q = float(np.mean(k_queries))
        results[pol] = {
            "known_cohort": {
                "n": n_k,
                "accepted_rate": round(k_accepted / n_k, 4),
                "accepted_accuracy": round(k_correct / k_accepted, 4) if k_accepted > 0 else 0.0,
                "selective_risk": sel_risk,
                "remaining_ambiguous_rate": round(k_ambig / n_k, 4),
                "false_unknown_rate": round(k_unk / n_k, 4),
            },
            "efficiency": {
                "mean_queries": round(mean_q, 4),
                "mean_total_cost": round(float(np.mean(k_costs)), 4),
                "mean_latency_ms": round(float(np.mean(k_lats)), 3),
                "mean_entropy_reduction": round(float(np.mean(k_ent_red)), 4),
                "entropy_reduction_per_query": round(float(np.sum(k_ent_red) / max(np.sum(k_queries), 1)), 4),
                "duplicate_observations": dup_total,
                "overlapping_observations": ovl_total,
            },
            "information_gain_accuracy": {
                "step_count": len(pred_eigs),
                "spearman_corr_pred_vs_actual": eig_corr,
                "mae_nats": eig_mae,
            },
            "unknown_cohort": {
                "n": n_u,
                "unknown_abstention_rate": round(u_abstained / n_u, 4),
                "unknown_strict_detection_rate": round(u_strict_unk / n_u, 4),
                "unknown_false_acceptance_rate": round(u_false_accept / n_u, 4),
            },
        }

    return results
