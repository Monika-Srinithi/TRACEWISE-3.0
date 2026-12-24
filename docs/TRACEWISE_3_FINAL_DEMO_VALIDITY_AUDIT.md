# TRACEWISE 3.0 — Final Demonstration Validity Audit

**Audit Date:** 2026-12-21  
**Scope:** Live 12-process demonstration rehearsal, telemetry/catalogue route verification, fixture vs. live data provenance, and hackathon presentation wording.

---

## 1. Exact Experiment IDs & Origins

| Experiment / Investigation ID | Origin | Live or Fixture? | Observed Role |
|---|---|---|---|
| `EXP_9495D01009` (and earlier `EXP_2F6E277CC7`) | Live Phase 2 `POST :8007/experiments` (`broker_backlog`, `visibility_delay_sec=2.2`, `seed=9901`) | **Live OS Process** | Injected into live Phase 1 `broker` (`:8002`); observed via `POST :8016/investigation/execute` (`Q_BROKER_QUEUE` -> `value: 9.0`) and 3 live `TelemetrySample` snapshots (`:8006/snapshot?refresh=true`). |
| `EXP_EVL_1134_31134` | `data/twin/datasets_expanded/evaluation.json` (`PAIR::consumer_slowdown+schema_corruption`) | **Evaluation Fixture** | Used to demonstrate singleton `ACCEPTED_KNOWN_DIAGNOSIS` -> Phase 7 `/evidence/commit` -> Phase 8 `REHEARSAL_APPROVED`. Did **not** come from `EXP_9495D01009` or `EXP_2F6E277CC7`. |
| `EXP_UNK_0010_51010` | `data/abstention/unknown_fault_cohort.json` (`UNKNOWN::extreme_processor_regime`) | **Evaluation Fixture** | Used to demonstrate `UNKNOWN_OR_OUT_OF_MODEL` abstention -> Phase 8 `UNSUPPORTED_DIAGNOSIS`. |

*Note on rehearsal script location:* The live rehearsal orchestrator was executed from the conversation scratch directory (`run_live_demo_rehearsal.py`) rather than `scripts/run_live_demo_rehearsal.py`, leaving repository application code and evaluation datasets completely unmodified.

---

## 2. Actual Service-to-Service Communication Paths Verified

1. **Phase 1 Internal Flow (`:8001`–`:8006`):** `producer` -> `broker` -> `consumer` -> `schema_validator` -> `processor`, scraped by `telemetry` (`:8006`).
2. **Phase 2 -> Phase 1 (`:8007` -> `:8002`):** `fault_controller` (`EXP_9495D01009`) activated and stopped `broker_backlog` hook on `:8002`, persisting ground truth in isolated `demo_ground_truth.db`.
3. **Phase 6 -> Phase 1 Read-Only Connector (`:8016` -> `:8002`):** `POST :8016/investigation/execute` with `{"query_id": "Q_BROKER_QUEUE"}` queried `http://127.0.0.1:8002/streams/shipment_events/metrics` and returned `{"query_id": "Q_BROKER_QUEUE", "value": 9.0, "target_feature_name": "broker_pending_count__mean"}`.
4. **Live Telemetry -> Phase 4 & Phase 5 (`:8006` + `:8002` -> `:8014`, `:8015`):**
   - `GET :8006/snapshot?refresh=true` returned keys `["deployment_version", "last_scrape_at", "observation_timestamp", "schema_version", "services_health", "services_metrics"]`.
   - 3 live `TelemetrySample` snapshots collected during `EXP_9495D01009` produced:
     - Phase 4 (`POST :8014/diagnose`): `consumer_slowdown` (`0.9993`)
     - Phase 5 (`POST :8015/diagnose/verified`): `AMBIGUOUS_DIAGNOSIS` with conformal set `["broker_backlog", "NORMAL", "PAIR::broker_backlog+schema_corruption"]` (correctly retaining the true fault `broker_backlog` and abstaining from overconfident singleton acceptance).
5. **Phases 4, 5, 7, 8 HTTP APIs (`:8014`, `:8015`, `:8017`, `:8018`):** All health checks and workflow endpoints succeeded; `demo_evidence_registry.db` recorded `committed_evidence: 1`, `manifests: 1`; clean shutdown left `0` orphan processes.

---

## 3. Successful vs. Unsuccessful API Calls

- **Corrected Failed Probes from Initial Run:**
  - `GET :8006/telemetry/summary` -> `404` (`{"detail": ...}`) — **Corrected to** `GET :8006/snapshot?refresh=true` (`200 OK`, live metrics).
  - `POST :8016/investigation/execute` (`"Q_BROKER_PENDING"`) -> `null` — **Corrected to** `"Q_BROKER_QUEUE"` (`200 OK`, `value: 9.0`).
- **Remaining Limitation:** Live 3-sample transient telemetry during `EXP_9495D01009` yields `AMBIGUOUS_DIAGNOSIS` in Phase 5 (consistent with Phase 5's overlapping-fingerprint behavior), so the `REHEARSAL_APPROVED` end-to-end demo relies on the held-out singleton fixture `EXP_EVL_1134_31134`. Docker Compose (`platform/docker-compose.yml`) remains untested on this host.

---

## 4. Recommended Wording for the Hackathon Presentation

> *"TRACEWISE 3.0 runs 12 independent FastAPI services natively on localhost: a 6-service logistics platform, an isolated fault-injection controller, and separate Bayesian, conformal, read-only investigation, SHA-256 evidence-verification, and counterfactual rehearsal services. We demonstrate live fault injection propagating into read-only investigation queries and conformal abstention sets, and we demonstrate full singleton approval, unknown-fault rejection, manifest tampering detection, and unsafe-intervention blocking over live HTTP using held-out evaluation cohorts."*
