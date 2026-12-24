# TRACEWISE 3.0 — Final End-to-End Demo Runbook

**Environment:** Windows / Python 3.11.9 (`PYTHONPATH=.`)  
**Safety Guarantee:** All demonstration workflows use read-only connectors, temporary SQLite evidence registries, or isolated twin simulation (`CounterfactualTwinRuntime`). No demonstration modifies production data or executes live remediation.

---

## 1. Available Service Entry Points & Startup Sequence

### A. Live Operational Platform (Phases 1–2)
1. **Start the 6-service native multi-process logistics platform** (`scripts/run_local_platform.py`):
   - Startup order inside `start_platform()`:
     1. `telemetry` (`logistics_platform.telemetry.app:app`, port `8006`)
     2. `broker` (`logistics_platform.broker.app:app`, port `8002`)
     3. `schema_validator` (`logistics_platform.schema_validator.app:app`, port `8004`)
     4. `processor` (`logistics_platform.processor.app:app`, port `8005`)
     5. `producer` (`logistics_platform.producer_api.app:app`, port `8001`)
     6. `consumer` (`logistics_platform.consumer.app:app`, port `8003`)
   - Command:
     ```powershell
     python -m scripts.run_local_platform --data-dir data/demo_platform
     ```
2. **Start the isolated Fault Injection Controller (Phase 2)** in a separate terminal (only when demonstrating live fault injection):
   - Entrypoint: `fault_injector.app:create_app` (FastAPI factory, e.g., `--port 8007 --factory`).
   - Authentication header: `X-Fault-Controller-Token` (default `DEFAULT_CONTROLLER_TOKEN`, configurable via `TW_FAULT_CONTROLLER_TOKEN`).
   - Experiment payload schema (`CreateExperimentRequest`): `{"faults": [{"fault_type": "broker_backlog", "parameters": {"visibility_delay_sec": 1.8}}], "seed": 9901}`.
   - `ground_truth.db` path is controlled via `TW_GROUND_TRUTH_DB` and remains strictly isolated from operational telemetry.

### B. Diagnosis, Abstention, Investigation, Verification & Counterfactual APIs (Phases 4–8)
Each cognitive/verification service exposes a FastAPI factory (`create_app` / `create_counterfactual_app`):
- **Phase 4 Bayesian Diagnosis:** `tracewise.diagnosis.inference_service:create_app` (`/health`, `/diagnose/model-info`, `/diagnose`, `/diagnose/batch`)
- **Phase 5 Conformal Abstention:** `tracewise.abstention.inference_service:create_app` (`/health`, `/abstention/model-info`, `/abstention/calibration-info`, `/diagnose/verified`, `/diagnose/verified/batch`)
- **Phase 6 Investigation Planner:** `tracewise.investigation.inference_service:create_app` (`/health`, `/investigation/model-info`, `/investigation/query-catalogue`, `/investigation/status`, `/investigation/plan`, `/investigation/execute`, `/investigation/run`)
- **Phase 7 Evidence Verification:** `tracewise.evidence_verification.inference_service:create_app` (`/evidence/health`, `/evidence/model-info`, `/evidence/status`, `/evidence/commit`, `/evidence/verify-commitment`, `/evidence/necessity`, `/evidence/verify`, `/evidence/manifest/{investigation_id}`)
- **Phase 8 Counterfactual Rehearsal:** `tracewise.counterfactual.inference_service:create_counterfactual_app` (`/counterfactual/health`, `/counterfactual/status`, `/counterfactual/model-info`, `/counterfactual/interventions`, `/counterfactual/plan`, `/counterfactual/rehearse`, `/counterfactual/rehearse/batch`, `/counterfactual/result/{id}`, `/counterfactual/report/{id}`)

---

## 2. Verification Status: Live vs. Fixture-Based vs. Untested

| Category | Status | Observed Evidence |
|---|---|---|
| **Independently Health-Checked Native Processes (12 OS Processes)** | **TESTED & VERIFIED** | Ports `8001`–`8006` (`scripts/run_local_platform.py`), `8007` (`fault_injector.app:create_app`), `8014`–`8018` (Phases 4–8 FastAPI apps) all returned HTTP 200 healthy and exited with `clean_shutdown_orphan_count: 0`. |
| **Actual Live Operational Data Propagation (Phase 1 -> 2 -> 6 & Phase 1+2 -> 4+5)** | **TESTED & VERIFIED** | `GET :8006/snapshot?refresh=true` returned live metrics (`services_health`, `services_metrics`, `observation_timestamp`). During live Phase 2 `broker_backlog` fault `EXP_9495D01009`, `POST :8016/investigation/execute` (`{"query_id": "Q_BROKER_QUEUE"}`) returned live `value: 9.0` (`broker_pending_count__mean`). Three live `TelemetrySample` snapshots sent to `:8014/diagnose` and `:8015/diagnose/verified` produced Bayesian top `consumer_slowdown` (`0.9993`) and Conformal `AMBIGUOUS_DIAGNOSIS` (`["broker_backlog", "NORMAL", "PAIR::broker_backlog+schema_corruption"]`, capturing the true injected fault `broker_backlog` and abstaining rather than mis-accepting). |
| **Successfully Exercised HTTP Workflows (Phases 4–8)** | **TESTED & VERIFIED** | `POST :8014/diagnose`, `POST :8015/diagnose/verified`, `POST :8017/evidence/commit`, `POST :8017/evidence/verify-commitment`, `POST :8018/counterfactual/plan`, `POST :8018/counterfactual/rehearse` all succeeded over live HTTP. |
| **Evaluation-Fixture-Based Demonstrations** | **TESTED & VERIFIED (FIXTURE INPUTS)** | `REHEARSAL_APPROVED` (`EXP_EVL_1134_31134`, `PAIR::consumer_slowdown+schema_corruption` from `data/twin/datasets_expanded/evaluation.json`) and `UNKNOWN_OR_OUT_OF_MODEL` (`EXP_UNK_0010_51010` from `data/abstention/unknown_fault_cohort.json`) use saved evaluation fixtures—NOT telemetry from `EXP_9495D01009`. |
| **Untested / Out-of-Scope Operations** | **UNTESTED** | Docker Compose stack (`platform/docker-compose.yml`) is untested because Docker is not installed on this Windows host. Earlier failed probes (`GET :8006/telemetry/summary` and `query_id="Q_BROKER_PENDING"`) were corrected to `GET :8006/snapshot?refresh=true` and `Q_BROKER_QUEUE`. |

---

## 3. Shutdown & Cleanup Commands

- **Native Multi-Process Platform (`run_local_platform.py`):** Press `Ctrl+C` in the terminal running `run_local_platform.py` (handled cleanly via `stop_platform()`, terminating all 6 Uvicorn child processes).
- **In-Process FastAPI `TestClient` Demo:** Exits automatically when the Python process completes; temporary evidence registries created under `tempfile.TemporaryDirectory()` are removed automatically.
