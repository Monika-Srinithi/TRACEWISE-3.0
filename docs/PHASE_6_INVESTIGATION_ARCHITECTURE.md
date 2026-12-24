# TRACEWISE 3.0 – Phase 6 Investigation Architecture

## 1. Module Layout (`tracewise/investigation/`)

- `config.py`: `InvestigationConfig` (`max_steps=5`, `total_cost_budget=8.0`, `max_query_latency_ms=2000.0`, `min_eig_threshold=0.002`, `latency_cost_weight=0.25`).
- `schemas.py`: `QueryDefinition`, `EvidenceObservation` (`EVD_XXXX`), `QueryRankItem`, `InvestigationStepRecord`, `InvestigationResult`.
- `query_catalogue.py`: 8 approved read-only queries mapped to real Phase 1 endpoints (`producer`, `broker`, `consumer`, `schema_validator`, `processor`, `telemetry`, `processor_db` SQLite RO).
- `candidate_generator.py`: Filters queries by duplicate ID, overlap group, budget, latency limit, and service availability.
- `information_gain.py`: Shannon entropy and Expected Information Gain `IG(Q)` over 15-bin Gaussian CDF likelihoods derived from Phase 3 learned fingerprints.
- `cost_model.py` & `query_ranker.py`: Cost-adjusted utility `IG(Q) / EffectiveCost(Q)` supporting `cost_aware_ig`, `ig_only`, `fixed_priority`, and `random`.
- `connector_interface.py` & `read_only_connectors.py`: `LiveReadOnlyConnector` (GET + `mode=ro` SQLite) and `ReplayReadOnlyConnector`.
- `observation_validator.py` & `evidence_integrator.py`: Validates `EVD_` ID, freshness, duplicates, and `overlap_group` collisions without double-counting.
- `investigation_planner.py`, `investigation_controller.py`, `evaluation.py`, `inference_service.py`: Active loop + read-only FastAPI endpoints (`/investigation/plan`, `/execute`, `/run`, `/query-catalogue`, `/status`, `/model-info`, `/health`).
