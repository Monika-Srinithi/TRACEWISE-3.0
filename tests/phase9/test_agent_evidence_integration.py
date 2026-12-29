"""Unit & contract tests for catalogue-driven Phase 6 -> Phase 7 agent evidence selection."""

from __future__ import annotations

import json
from pathlib import Path

from tracewise.agents.evidence_selector import (
    build_evidence_record_from_observation,
    make_evidence_id,
    select_relevant_queries,
)
from tracewise.agents.tools import build_feature_vector_from_samples
from tracewise.evidence_verification.evidence_id_validator import (
    EVIDENCE_ID_PATTERN,
    validate_evidence_ids,
)
from tracewise.evidence_verification.provenance_verifier import verify_provenance
from tracewise.evidence_verification.schemas import EvidenceRecord
from tracewise.investigation.read_only_connectors import ReplayReadOnlyConnector
from tracewise.twin.schemas import FeatureVector


def test_select_relevant_queries_is_hypothesis_driven_and_overlap_deduped() -> None:
    pair_qs = select_relevant_queries(["PAIR::consumer_slowdown+schema_corruption"])
    pair_ids = {q.query_id for q in pair_qs}
    assert "Q_CONSUMER_LAT" in pair_ids
    assert "Q_VALIDATOR_ERR" in pair_ids
    assert "Q_BROKER_DLQ" in pair_ids
    # No duplicate overlap groups
    groups = [q.overlap_group for q in pair_qs]
    assert len(groups) == len(set(groups))

    # Processor slowdown selects HTTP Q_PROCESSOR_LAT over SQL_RO Q_PROCESSOR_DB_RO (same overlap_group)
    proc_qs = select_relevant_queries(["processor_slowdown"])
    proc_ids = [q.query_id for q in proc_qs]
    assert "Q_PROCESSOR_LAT" in proc_ids
    assert "Q_PROCESSOR_DB_RO" not in proc_ids

    # Schema corruption includes validator & DLQ, not only broker queue
    schema_qs = select_relevant_queries(["schema_corruption"])
    schema_ids = {q.query_id for q in schema_qs}
    assert {"Q_VALIDATOR_ERR", "Q_BROKER_DLQ"}.issubset(schema_ids)

    # UNKNOWN/NORMAL falls back safely to read-only health/queue context
    unk_qs = select_relevant_queries(["UNKNOWN::something_new"])
    assert {q.query_id for q in unk_qs} == {"Q_TELEMETRY_HEALTH", "Q_BROKER_QUEUE"}


def test_evidence_id_format_and_missing_value_rejection() -> None:
    for exp_id in ["EXP_1", "EXP_LONG_EXPERIMENT_NAME_1234567890", "x"]:
        eid = make_evidence_id(exp_id, 1)
        assert EVIDENCE_ID_PATTERN.match(eid), eid

    q = select_relevant_queries(["broker_backlog"])[0]
    assert (
        build_evidence_record_from_observation(
            experiment_id="EXP_MISS",
            index=1,
            query_def=q,
            obs={"query_id": q.query_id, "source_id": "", "value": 5.0, "observation_timestamp": "2026-12-28T00:00:00Z"},
        )
        is None
    )
    assert (
        build_evidence_record_from_observation(
            experiment_id="EXP_MISS",
            index=1,
            query_def=q,
            obs={"query_id": q.query_id, "source_id": "http://127.0.0.1:8002/x", "value": None, "observation_timestamp": "2026-12-28T00:00:00Z"},
        )
        is None
    )


def test_replay_connector_records_pass_phase7_id_and_provenance_validation() -> None:
    # Uses existing saved evaluation dataset strictly for contract verification (no hardcoded fixture ID)
    eval_data = json.loads(Path("data/twin/datasets_expanded/evaluation.json").read_text(encoding="utf-8"))
    rec = next(r for r in eval_data["records"] if r["hypothesis_id"] == "PAIR::consumer_slowdown+schema_corruption")
    fv_dict = build_feature_vector_from_samples(rec["samples"], coverage=1.0)
    fv = FeatureVector(**fv_dict)
    conn = ReplayReadOnlyConnector(fv)

    exp_id = f"CONTRACT_{rec['experiment_id']}"
    qs = select_relevant_queries([rec["hypothesis_id"]])
    ev_models = []
    for idx, q in enumerate(qs, start=1):
        obs, _ = conn.execute_query(q)
        raw_rec = build_evidence_record_from_observation(
            experiment_id=exp_id,
            index=idx,
            query_def=q,
            obs=obs.model_dump(),
        )
        assert raw_rec is not None
        ev_models.append(EvidenceRecord(**raw_rec))

    assert len(ev_models) >= 3
    id_res = validate_evidence_ids(ev_models, expected_investigation_id=exp_id)
    assert id_res.all_valid, id_res
    prov_res = verify_provenance(ev_models, expected_investigation_id=exp_id)
    assert prov_res.all_verified, prov_res
