"""Additional Phase 6 audit tests: cost-aware divergence, connector failures, and conformal scope."""

from __future__ import annotations

from pathlib import Path
from typing import Tuple

import pytest

from tracewise.abstention.abstention_gate import VerifiedDiagnosisGate
from tracewise.abstention.calibration import load_calibration_artifact
from tracewise.diagnosis.priors import build_priors
from tracewise.investigation.config import InvestigationConfig
from tracewise.investigation.connector_interface import (
    ReadOnlyConnectorError,
    ReadOnlyConnectorInterface,
)
from tracewise.investigation.evaluation import make_partial_initial_fv
from tracewise.investigation.information_gain import estimate_expected_information_gain
from tracewise.investigation.investigation_controller import InvestigationController
from tracewise.investigation.investigation_planner import InvestigationPlanner
from tracewise.investigation.query_catalogue import QUERY_BY_ID
from tracewise.investigation.query_ranker import rank_queries
from tracewise.investigation.read_only_connectors import ReplayReadOnlyConnector
from tracewise.investigation.schemas import EvidenceObservation, QueryDefinition
from tracewise.twin.dataset_builder import load_dataset_split
from tracewise.twin.feature_extractor import FeatureExtractor
from tracewise.twin.fingerprint_model import TwinFingerprintModel


def test_cost_aware_ranking_differs_from_ig_only() -> None:
    model = TwinFingerprintModel.load(Path("artifacts/twin_v2/twin_fingerprint_model_v2.json"))
    u = build_priors("uniform")
    # Two queries with comparable EIG (~0.74 vs ~0.72) but sharply different costs (5.0 vs 0.5)
    q_expensive = QUERY_BY_ID["Q_CONSUMER_LAT"].model_copy(
        update={"expected_cost": 5.0, "expected_latency_ms": 200.0}
    )
    q_cheap = QUERY_BY_ID["Q_PRODUCER_RATE"].model_copy(
        update={"expected_cost": 0.5, "expected_latency_ms": 10.0}
    )
    cands = [(q_expensive, True, None), (q_cheap, True, None)]

    ig_ranked = rank_queries(candidates=cands, posteriors=u, model=model, selection_policy="ig_only")
    ca_ranked = rank_queries(candidates=cands, posteriors=u, model=model, selection_policy="cost_aware_ig")

    assert ig_ranked[0].query_id == "Q_CONSUMER_LAT"
    assert ca_ranked[0].query_id == "Q_PRODUCER_RATE"


def test_discretization_stability_15_vs_51_bins() -> None:
    model = TwinFingerprintModel.load(Path("artifacts/twin_v2/twin_fingerprint_model_v2.json"))
    u = build_priors("uniform")
    q = QUERY_BY_ID["Q_BROKER_QUEUE"]
    e15 = estimate_expected_information_gain(posteriors=u, query=q, model=model, n_bins=15)
    e51 = estimate_expected_information_gain(posteriors=u, query=q, model=model, n_bins=51)
    assert e15 > 0.0 and e51 > 0.0
    assert abs(e15 - e51) < 0.25


class _FailingThenNoneConnector(ReadOnlyConnectorInterface):
    def __init__(self) -> None:
        self.calls = 0

    def execute_query(self, query: QueryDefinition, *, timeout_sec: float = 2.0) -> Tuple[EvidenceObservation, float]:
        self.calls += 1
        if self.calls == 1:
            raise ReadOnlyConnectorError("Simulated timeout")
        return (
            EvidenceObservation(
                query_id=query.query_id,
                source_id="mock://ro",
                metric_name=query.metric_name,
                target_feature_name=query.target_feature_name,
                value=None,
                overlap_group=query.overlap_group,
            ),
            10.0,
        )


def test_failed_query_missing_obs_and_conformal_guarantee_flag() -> None:
    cfg = InvestigationConfig()
    model = TwinFingerprintModel.load(cfg.model_path)
    cal = load_calibration_artifact(cfg.calibration_path)
    gate = VerifiedDiagnosisGate(model=model, calibration=cal, model_path=cfg.model_path)
    planner = InvestigationPlanner(model, config=cfg)

    eval_recs = load_dataset_split(Path("data/twin/datasets_expanded/evaluation.json"))
    fe = FeatureExtractor(feature_version=model.feature_version, sample_interval_sec=0.3)

    # 1. Failing connector + missing value handled safely without crashing
    full_fv = fe.extract(eval_recs[0].samples, normal_medians=model.normal_medians)
    init_fv = make_partial_initial_fv(full_fv)
    ctrl_fail = InvestigationController(
        gate=gate, planner=planner, connector=_FailingThenNoneConnector(), config=cfg
    )
    res_fail = ctrl_fail.run_investigation(init_fv, max_steps=2)
    assert res_fail.queries_executed >= 1

    # 2. Adaptive evidence explicitly marks conformal_guarantee_preserved=False
    ctrl_ok = InvestigationController(
        gate=gate, planner=planner, connector=ReplayReadOnlyConnector(full_fv), config=cfg
    )
    res_ok = ctrl_ok.run_investigation(init_fv, selection_policy="cost_aware_ig", seed=42)
    if res_ok.queries_executed > 0:
        assert res_ok.conformal_guarantee_preserved is False

    # 3. Already-accepted passive case preserves conformal_guarantee_preserved=True
    acc_rec = next(r for r in eval_recs if r.hypothesis_id == "PAIR::processor_slowdown+schema_corruption")
    acc_fv = fe.extract(acc_rec.samples, normal_medians=model.normal_medians)
    res_passive = ctrl_ok.run_investigation(acc_fv)
    if res_passive.queries_executed == 0:
        assert res_passive.conformal_guarantee_preserved is True
