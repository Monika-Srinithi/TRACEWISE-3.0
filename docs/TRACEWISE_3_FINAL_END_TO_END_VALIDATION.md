# TRACEWISE 3.0 — Final Full-Stack End-to-End Validation

**Validation Date:** 2026-12-23  
**Fresh Live Experiment ID:** `EXP_C3B33A7FB8` (`broker_backlog`, `visibility_delay_sec=2.2`)  
**Agentic Workflow ID:** `WF_0366E04AEB` (`LIVE_OPERATIONAL`, model `qwen2.5:3b`)  
**Preservation Guarantee:** No trained models, calibration cohorts, or historical evaluation datasets were modified.

---

## 1. Phase A — Environment Startup

All 13 backend services and the Vite frontend started cleanly with `0` conflicting processes and `0` active fault experiments:
- **Phase 1 (`8001`–`8006`):** `producer`, `broker`, `consumer`, `schema_validator`, `processor`, `telemetry` → all `healthy`.
- **Phase 2 (`8007`):** `fault_controller` → `healthy` (`active_running_experiments: 0`).
- **Phases 4–8 (`8014`–`8018`):** `diagnosis_p4` (`healthy`), `abstention_p5` (`healthy`), `investigation_p6` (`healthy`), `evidence_p7` (`healthy`), `counterfactual_p8` (`ok`).
- **Agent Orchestrator (`8019`):** `agent_orchestrator` → `healthy` (`ollama_connected: true`, `["qwen2.5:3b", "llama3.2:3b"]`).
- **Frontend (`5173`):** `http://127.0.0.1:5173/` → `HTTP 200`.

---

## 2. Phases B & C — Fresh Live Experiment (`EXP_C3B33A7FB8`) Across Phases 1–8

| Phase | Input / Trigger | Observed Output & Status | Timestamp (UTC) |
|---|---|---|---|
| **Phase 1** | Live `GET :8006/snapshot?refresh=true` & `GET :8002/streams/shipment_events/metrics` | 3 live `TelemetrySample` snapshots captured | `2026-12-23T15:59:55Z`–`16:00:03Z` |
| **Phase 2** | `Inject broker_backlog & Run Agents…` (`EXP_C3B33A7FB8`) | `RUNNING` during workflow → `Stop & Recover` → `COMPLETED` (`RECOVERED` in `ground_truth.db`) | `2026-12-23T15:59:50Z` |
| **Phase 3** | Live feature vector evaluated via `TwinFingerprintModel` | Min Mahalanobis: `consumer_slowdown` (`d=2.08..4.26` range under host load) | `2026-12-23T16:00:03Z` |
| **Phase 4** | `POST :8014/diagnose` (`3` live samples) | `leading_hypothesis="consumer_slowdown"`, `posterior=1.0` | `2026-12-23T16:00:05Z` |
| **Phase 5** | `POST :8015/diagnose/verified` (`3` live samples) | `AMBIGUOUS_DIAGNOSIS: [broker_backlog, NORMAL, PAIR::broker_backlog+schema_corruption]` (captured true fault `broker_backlog` & abstained) | `2026-12-23T16:00:05Z` |
| **Phase 6** | `POST :8016/investigation/run` + `POST :8016/investigation/execute` (`Q_BROKER_QUEUE`) | `0` adaptive queries (100% initial coverage overlap protection); direct read-only `Q_BROKER_QUEUE` returned live backlog | `2026-12-23T16:00:09Z`–`16:00:12Z` |
| **Phase 7** | `POST :8017/evidence/commit` + `POST :8017/evidence/verify` (`EVD_EXP_C3B33A7FB8_01`) | `id_validation.all_valid=True`, `provenance_validation.all_verified=True` (`VERIFIED_PROVENANCE`), `integrity_validation.valid=True`, `manifest_hash=014fa1cfe79a...`, `gate_decision=INCONCLUSIVE_VERIFICATION` | `2026-12-23T16:00:12Z`–`16:00:15Z` |
| **Phase 8** | `POST :8018/counterfactual/rehearse` | `UNSUPPORTED_DIAGNOSIS` (refused rehearsal because Phase 5 abstained) | `2026-12-23T16:00:15Z`–`16:00:16Z` |

---

## 3. Phase D — Eight-Agent Local Ollama Execution (`WF_0366E04AEB`)

- **Total SSE Events:** `49` (`workflow_started`, `model_ready`, agent/tool/LLM events, `workflow_completed`).
- **Inter-Agent Messages:** `8` messages all bound to `EXP_C3B33A7FB8` and `EVD_EXP_C3B33A7FB8_01`.
- **Per-Agent Execution (Persisted in `data/local_runtime/agent_workflows.db`):**

| Agent | Status | Model | Started (UTC) | Completed (UTC) | Duration (ms) | Tools | LLM Chars |
|---|---|---|---|---|---:|---:|---:|
| `orchestrator_agent` | `completed` | `qwen2.5:3b` | `15:59:50.935` | `15:59:55.779` | `4844.01` | 1 | 652 |
| `telemetry_analyst` | `completed` | `qwen2.5:3b` | `15:59:55.784` | `16:00:03.021` | `7236.99` | 6 | 670 |
| `twin_analyst` | `completed` | `qwen2.5:3b` | `16:00:03.027` | `16:00:05.642` | `2616.34` | 1 | 447 |
| `diagnosis_agent` | `rejected` | `qwen2.5:3b` | `16:00:05.654` | `16:00:09.386` | `3731.54` | 1 | 575 |
| `investigation_agent` | `completed` | `qwen2.5:3b` | `16:00:09.393` | `16:00:12.957` | `3563.43` | 2 | 427 |
| `evidence_auditor` | `rejected` | `qwen2.5:3b` | `16:00:12.963` | `16:00:15.173` | `2209.38` | 2 | 276 |
| `counterfactual_safety` | `rejected` | `qwen2.5:3b` | `16:00:15.189` | `16:00:16.836` | `1648.84` | 1 | 173 |
| `decision_coordinator` | `completed` | `qwen2.5:3b` | `16:00:16.884` | `16:00:18.925` | `2038.29` | 0 | 541 |

- **Final Deterministic Decision:** **`ABSTAIN`** (LLM coordinator summary respected Phases 5, 7, and 8 gates; zero production remediation executed).

---

## 4. Clean Shutdown & Database Integrity

- All 13 backend services (`8001`–`8007`, `8014`–`8019`) and Vite (`5173`) stopped cleanly (`ALL_PORTS_CLEAR_NO_ORPHANS`).
- SQLite `PRAGMA integrity_check`: `agent_workflows.db`, `evidence_registry.db`, `ground_truth.db`, `broker.db`, `operational.db`, and `telemetry.db` all returned **`ok`**.
