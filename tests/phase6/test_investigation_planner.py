"""Comprehensive unit, read-only integration, API, and isolation tests for Phase 6."""

from __future__ import annotations

import inspect
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from scripts.run_local_platform import start_platform, stop_platform
from tracewise.abstention.abstention_gate import VerifiedDiagnosisGate
from tracewise.abstention.calibration import load_calibration_artifact
from tracewise.abstention.schemas import DecisionStatus
from tracewise.diagnosis.priors import build_priors
from tracewise.investigation import (
    candidate_generator,
    config,
    connector_interface,
    cost_model,
    evidence_integrator,
    inference_service,
    information_gain,
    investigation_controller,
    investigation_planner,
    observation_validator,
    query_catalogue,
    query_ranker,
    read_only_connectors,
)
from tracewise.investigation.config import InvestigationConfig
from tracewise.investigation.connector_interface import ReadOnlyConnectorError
from tracewise.investigation.cost_model import compute_cost_adjusted_utility, compute_effective_cost
from tracewise.investigation.evaluation import make_partial_initial_fv
from tracewise.investigation.evidence_integrator import integrate_observation
from tracewise.investigation.inference_service import create_app
from tracewise.investigation.information_gain import (
    _discretized_likelihoods,
    estimate_expected_information_gain,
    shannon_entropy,
)
from tracewise.investigation.investigation_controller import InvestigationController
from tracewise.investigation.investigation_planner import InvestigationPlanner
from tracewise.investigation.observation_validator import validate_observation
from tracewise.investigation.query_catalogue import QUERY_BY_ID
from tracewise.investigation.read_only_connectors import (
    LiveReadOnlyConnector,
    ReplayReadOnlyConnector,
)
from tracewise.investigation.schemas import EvidenceObservation, QueryDefinition
from tracewise.twin.dataset_builder import load_dataset_split
from tracewise.twin.feature_extractor import FeatureExtractor
from tracewise.twin.fingerprint_model import TwinFingerprintModel


def _load_components():
    cfg = InvestigationConfig()
    model = TwinFingerprintModel.load(cfg.model_path)
    cal = load_calibration_artifact(cfg.calibration_path)
    gate = VerifiedDiagnosisGate(model=model, calibration=cal, model_path=cfg.model_path)
    planner = InvestigationPlanner(model, config=cfg)
    return cfg, model, gate, planner


def test_entropy_eig_and_likelihood_normalization() -> None:
    _, model, _, _ = _load_components()
    u = build_priors("uniform")
    h_u = shannon_entropy(u)
    assert h_u == pytest.approx(2.772589, abs=1e-4)

    liks = _discretized_likelihoods(model, "processor_latency_p99_ms__max", list(u.keys()), n_bins=15)
    for h, probs in liks.items():
        assert len(probs) == 15
        assert sum(probs) == pytest.approx(1.0, abs=1e-6)

    eig_proc = estimate_expected_information_gain(
        posteriors=u, query=QUERY_BY_ID["Q_PROCESSOR_LAT"], model=model
    )
    eig_health = estimate_expected_information_gain(
        posteriors=u, query=QUERY_BY_ID["Q_TELEMETRY_HEALTH"], model=model
    )
    assert eig_proc > 0.0
    assert eig_proc > eig_health  # processor_latency separates faults much better than constant 0 health


def test_cost_model_ranking_budget_and_duplicate_overlap_protection() -> None:
    _, model, _, planner = _load_components()
    u = build_priors("uniform")
    q = QUERY_BY_ID["Q_PROCESSOR_LAT"]
    eff = compute_effective_cost(q, latency_cost_weight=0.25)
    assert eff == pytest.approx(1.4 + 0.25 * 0.2)
    assert compute_cost_adjusted_utility(0.5, eff) == pytest.approx(0.5 / eff, abs=1e-5)

    # Budget exhaustion marks expensive queries infeasible
    ranked = planner.plan_next(
        posteriors=u,
        executed_query_ids={"Q_PRODUCER_RATE"},
        observed_overlap_groups={"producer_rate"},
        remaining_budget=1.3,
        selection_policy="cost_aware_ig",
    )
    by_id = {r.query_id: r for r in ranked}
    assert by_id["Q_PRODUCER_RATE"].feasible is False
    assert by_id["Q_TELEMETRY_HEALTH"].feasible is False  # cost 2.0 > 1.3
    assert by_id["Q_BROKER_QUEUE"].feasible is True

    # Duplicate & overlap detection in validator + integrator
    obs1 = EvidenceObservation(
        query_id="Q_PROCESSOR_LAT",
        source_id="http://127.0.0.1:8005/metrics",
        window_start="t0",
        window_end="t1",
        metric_name="latency_p99_ms",
        target_feature_name="processor_latency_p99_ms__max",
        value=250.0,
        overlap_group="processor_lat",
    )
    v1 = validate_observation(obs1, seen_keys=set(), observed_overlap_groups=set())
    assert not v1.is_duplicate and not v1.is_overlapping

    # Same query/window -> duplicate
    v_dup = validate_observation(
        obs1, seen_keys={("Q_PROCESSOR_LAT", "t0", "t1")}, observed_overlap_groups={"processor_lat"}
    )
    assert v_dup.is_duplicate is True

    # Different query in same overlap_group -> overlapping, excluded from statistical integration
    obs_db = EvidenceObservation(
        query_id="Q_PROCESSOR_DB_RO",
        source_id="sqlite_ro://processor_db",
        window_start="t0",
        window_end="t1",
        metric_name="db_processing_latency_avg_ms",
        target_feature_name="processor_latency_p99_ms__max",
        value=240.0,
        overlap_group="processor_lat",
    )
    v_ovl = validate_observation(
        obs_db, seen_keys={("Q_PROCESSOR_LAT", "t0", "t1")}, observed_overlap_groups={"processor_lat"}
    )
    assert v_ovl.is_overlapping is True

    eval_recs = load_dataset_split(Path("data/twin/datasets_expanded/evaluation.json"))
    fe = FeatureExtractor(feature_version=model.feature_version, sample_interval_sec=0.3)
    full_fv = fe.extract(eval_recs[0].samples, normal_medians=model.normal_medians)
    init_fv = make_partial_initial_fv(full_fv)
    _, out_obs = integrate_observation(init_fv, v_ovl)
    assert out_obs.statistically_integrated is False


def test_investigation_loop_unknown_preservation_and_repeatability() -> None:
    cfg, model, gate, planner = _load_components()
    eval_recs = load_dataset_split(Path("data/twin/datasets_expanded/evaluation.json"))
    unk_recs = load_dataset_split(Path("data/abstention/unknown_fault_cohort.json"))
    fe = FeatureExtractor(feature_version=model.feature_version, sample_interval_sec=0.3)

    # Known case: deterministic repeatability
    rec = next(r for r in eval_recs if r.hypothesis_id == "PAIR::consumer_slowdown+processor_slowdown")
    full_fv = fe.extract(rec.samples, normal_medians=model.normal_medians)
    init_fv = make_partial_initial_fv(full_fv)
    ctrl = InvestigationController(
        gate=gate, planner=planner, connector=ReplayReadOnlyConnector(full_fv), config=cfg
    )
    res1 = ctrl.run_investigation(init_fv, selection_policy="cost_aware_ig", seed=42)
    res2 = ctrl.run_investigation(init_fv, selection_policy="cost_aware_ig", seed=42)
    assert [s.selected_query_id for s in res1.steps] == [s.selected_query_id for s in res2.steps]
    assert [s.predicted_eig for s in res1.steps] == [s.predicted_eig for s in res2.steps]
    assert res1.final_entropy == res2.final_entropy
    assert res1.final_verified_response.model_dump() == res2.final_verified_response.model_dump()
    assert res1.queries_executed >= 1
    assert res1.duplicate_count == 0

    # Unknown out-of-model case must NEVER be converted to an accepted known diagnosis
    u_rec = next(r for r in unk_recs if r.hypothesis_id == "UNKNOWN::extreme_processor_regime")
    u_full = fe.extract(u_rec.samples, normal_medians=model.normal_medians)
    u_init = make_partial_initial_fv(u_full)
    u_ctrl = InvestigationController(
        gate=gate, planner=planner, connector=ReplayReadOnlyConnector(u_full), config=cfg
    )
    u_res = u_ctrl.run_investigation(u_init, selection_policy="cost_aware_ig", seed=42)
    assert u_res.final_status == DecisionStatus.UNKNOWN_OR_OUT_OF_MODEL
    assert u_res.accepted_hypothesis is None


def test_connector_read_only_enforcement_and_live_platform(tmp_path: Path) -> None:
    # Reject non-SELECT SQL and disallowed HTTP methods
    bad_sql = QueryDefinition(
        query_id="Q_BAD",
        target_service="processor_db",
        metric_name="x",
        target_feature_name="x",
        endpoint="DELETE FROM processing_events",
        method="SQL_RO",
        expected_cost=1.0,
        expected_latency_ms=10.0,
        overlap_group="bad",
        description="bad",
    )
    db_file = tmp_path / "dummy.db"
    with sqlite3.connect(str(db_file)) as c:
        c.execute("CREATE TABLE processing_events (id INTEGER PRIMARY KEY, processing_latency_ms REAL);")
        c.execute("INSERT INTO processing_events VALUES (1, 12.5);")
        c.commit()

    conn = LiveReadOnlyConnector(service_urls={}, operational_db_path=db_file)
    with pytest.raises(ReadOnlyConnectorError, match="Rejected non-SELECT"):
        conn.execute_query(bad_sql)

    # Live multi-process read-only connector verification
    pdir = tmp_path / "live_ro"
    procs, urls = start_platform(data_dir=pdir, port_offset=900)
    try:
        live_conn = LiveReadOnlyConnector(
            service_urls=urls, operational_db_path=pdir / "operational.db"
        )
        obs_broker, lat = live_conn.execute_query(QUERY_BY_ID["Q_BROKER_QUEUE"])
        assert obs_broker.evidence_id.startswith("EVD_")
        assert obs_broker.value is not None and lat > 0.0

        obs_sql, _ = live_conn.execute_query(QUERY_BY_ID["Q_PROCESSOR_DB_RO"])
        assert obs_sql.value is not None and obs_sql.value >= 0.0
    finally:
        stop_platform(procs)


def test_api_endpoints_and_ground_truth_isolation() -> None:
    _, model, _, _ = _load_components()
    eval_recs = load_dataset_split(Path("data/twin/datasets_expanded/evaluation.json"))
    fe = FeatureExtractor(feature_version=model.feature_version, sample_interval_sec=0.3)
    full_fv = fe.extract(eval_recs[0].samples, normal_medians=model.normal_medians)
    init_fv = make_partial_initial_fv(full_fv)

    app = create_app(connector=ReplayReadOnlyConnector(full_fv))
    client = TestClient(app)

    assert client.get("/health").status_code == 200
    assert len(client.get("/investigation/query-catalogue").json()) == 8
    assert client.get("/investigation/model-info").status_code == 200

    plan_r = client.post("/investigation/plan", json={"feature_vector": init_fv.model_dump()})
    assert plan_r.status_code == 200 and len(plan_r.json()) == 8

    exec_r = client.post("/investigation/execute", json={"query_id": "Q_PROCESSOR_LAT"})
    assert exec_r.status_code == 200
    assert exec_r.json()["evidence_id"].startswith("EVD_")

    run_r = client.post("/investigation/run", json={"initial_feature_vector": init_fv.model_dump()})
    assert run_r.status_code == 200
    assert client.get("/investigation/status").json()["status"] == "COMPLETED"

    for mod in (
        candidate_generator,
        config,
        connector_interface,
        cost_model,
        evidence_integrator,
        inference_service,
        information_gain,
        investigation_controller,
        investigation_planner,
        observation_validator,
        query_catalogue,
        query_ranker,
        read_only_connectors,
    ):
        src = inspect.getsource(mod)
        assert "ground_truth" not in src
        assert "fault_injector" not in src
        assert "_control/fault" not in src
