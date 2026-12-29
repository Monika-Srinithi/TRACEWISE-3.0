# TRACEWISE 3.0 — Final Level 02 Agentic Integration Audit

**Audit Date:** 2026-12-28  
**Workspace:** `d:\Projects\TRACEWISE-3.0-main`  
**Primary LLM:** **`qwen2.5:3b`** (`llama3.2:3b` preserved untouched)  
**Preservation Verdict:** **PASS** — No historical models, calibration cohorts, or evaluation datasets modified (`twin_fingerprint_model_v2.json` SHA-256 = `2309a28c185c182a176edc01f24385c87a1af340680db8f9fd8b15d5edb46915`).  
**Final Verdict:** **LEVEL 02 COMPLETE & VALIDATED (NON-EXECUTING HUMAN APPROVAL GATE)**

---

## 1. Root Cause Resolved: Phase 6 → Phase 7 Evidence Selection

- **Previous Gap:** `tracewise/agents/orchestrator.py` executed and committed **only `Q_BROKER_QUEUE`** for every diagnosis (and queried live healthy `:8002` even during `EVALUATION_FIXTURE` runs). For non-broker hypotheses such as `PAIR::consumer_slowdown+schema_corruption`, Phase 7 leave-one-out necessity analysis classified `Q_BROKER_QUEUE` as `IRRELEVANT` (`TVD=0.0`), yielding `DIAGNOSIS_NOT_SUPPORTED`.
- **Fix Implemented (zero hardcoding, zero weakened gates):**
  - Added [tracewise/agents/evidence_selector.py](file:///d:/Projects/TRACEWISE-3.0-main/tracewise/agents/evidence_selector.py):
    - `select_relevant_queries()` filters `tracewise.investigation.query_catalogue.QUERY_CATALOGUE` by active diagnosed/candidate hypotheses, deduplicates strictly by `overlap_group`, prefers HTTP `GET` over `SQL_RO`, and orders deterministically by `(method_rank, expected_cost, query_id)`.
    - `build_evidence_record_from_observation()` preserves exact `source_id`, `query_id`, `metric_name`, `target_feature_name`, `value`, timestamps, and `overlap_group`; generates valid `^EVD_[A-Z0-9_]{4,32}$` IDs; returns `None` when `source_id` or `value` is missing (never fabricates data).
  - Updated [tracewise/agents/orchestrator.py](file:///d:/Projects/TRACEWISE-3.0-main/tracewise/agents/orchestrator.py):
    - In **`LIVE_OPERATIONAL`** mode: calls real `POST :8016/investigation/execute` for each selected relevant query via `LiveReadOnlyConnector` (authentic HTTP `source_id`s).
    - In **`EVALUATION_FIXTURE`** mode: uses existing `ReplayReadOnlyConnector` on the workflow's own `FeatureVector` (authentic `replay://<target_service>/<endpoint>` provenance; zero mixing with live healthy `:8002`).
    - Commits and verifies the full multi-record evidence set through existing Phase 7 APIs (`:8017/evidence/commit`, `:8017/evidence/verify`).
    - Evaluates Phase 8 (`:8018/counterfactual/rehearse`) using deterministic `resolve_eligible_intervention_id(target_hyp)` (no hardcoded `INT_INCREASE_BROKER_DRAIN`).
    - Calls Phase 9 (`:8020/remediation/packages/generate`) automatically after the coordinator verdict.
  - Added [scripts/run_full_stack.py](file:///d:/Projects/TRACEWISE-3.0-main/scripts/run_full_stack.py) launching all **14 native backend services** (`8001`–`8007`, `8014`–`8020`) with health checks and clean shutdown.

---

## 2. Separately Labelled End-to-End Live Validations (`qwen2.5:3b`)

### Scenario A — **GENUINE LIVE OPERATIONAL EXPERIMENT** (NOT a fixture)
- **Experiment / Workflow:** `EXP_5C14E2F01A` / `WF_F35641892B` (`LIVE_OPERATIONAL`, `broker_backlog`, `visibility_delay_sec=2.2`, `seed=9912`)
- **Agents Executed:** **`8/8`** genuine `qwen2.5:3b` responses
- **Dynamic Phase 6 Queries Executed (Live HTTP `:8016` → Phase 1):** `['Q_BROKER_QUEUE', 'Q_CONSUMER_LAT', 'Q_TELEMETRY_HEALTH']` (focus: `['consumer_slowdown', 'broker_backlog', 'NORMAL']`)
- **Evidence IDs:** `EVD_EXP_5C14E2F01A_01`, `EVD_EXP_5C14E2F01A_02`, `EVD_EXP_5C14E2F01A_03`
- **Phase 5 Gate:** `AMBIGUOUS_DIAGNOSIS` (correctly retained true fault `broker_backlog` and abstained)
- **Phase 7 Gate:** `id_all_valid=True`, `provenance_all_verified=True`, `integrity_valid=True`, `gate_decision=INCONCLUSIVE_VERIFICATION`
- **Phase 8 Gate:** `UNSUPPORTED_DIAGNOSIS`
- **Coordinator Verdict:** **`ABSTAIN`**
- **Phase 9 Package:** **`PKG_87A733B2C9`** → **`BLOCKED_INELIGIBLE`**, **`execution_status=NOT_EXECUTED`**
- **Fault Recovery:** `COMPLETED` (cleanly stopped via `:8007`)

### Scenario B — **EVALUATION FIXTURE** (Explicitly NOT a fresh live experiment)
- **Source Dataset:** `data/twin/datasets_expanded/evaluation.json` (dynamically selected singleton record `EXP_EVL_1134_31134`, `PAIR::consumer_slowdown+schema_corruption`; zero hardcoded fixture IDs in application code)
- **Approve Flow (`EXP_FIX_F94EE9` / `WF_F65FE34B6D`):**
  - **Agents Executed:** **`8/8`** genuine `qwen2.5:3b` responses (`44` SSE events, `8` inter-agent messages)
  - **Dynamic Phase 6 Queries (`ReplayReadOnlyConnector`):** `['Q_BROKER_QUEUE', 'Q_BROKER_DLQ', 'Q_VALIDATOR_ERR', 'Q_CONSUMER_LAT', 'Q_TELEMETRY_HEALTH']` (5 distinct overlap groups)
  - **Evidence IDs:** `EVD_EXP_FIX_F94EE9_01` through `EVD_EXP_FIX_F94EE9_05`
  - **Phase 5 Gate:** `ACCEPTED_KNOWN_DIAGNOSIS`
  - **Phase 7 Gate:** **`VERIFIED_DIAGNOSIS`** (`id_valid=True`, `prov_valid=True`, `integrity_valid=True`, `necessary_count=1`, manifest hash `9672c95de379f9e085c315f338a8c529d28cd991e0f23fb8a18dce259998f335`)
  - **Phase 8 Gate:** **`REHEARSAL_APPROVED`** (`INT_MULTI_COMPONENT_FIX`, `SAFE_IN_SIMULATION`)
  - **Coordinator Verdict:** **`ACCEPT`**
  - **Phase 9 Automatic Package:** **`PKG_7FED0E597F`** → initial **`PENDING_HUMAN_APPROVAL`**, `execution_status=NOT_EXECUTED`, `has_discrepancy_note=True` (`schema_corruption` `producer` vs. `schema_validator` preserved)
  - **Human Decisions:** `REQUEST_MODIFICATIONS` → `MODIFICATIONS_REQUESTED` (`NOT_EXECUTED`); `APPROVE` → `APPROVED_NOT_EXECUTED` (**`NOT_EXECUTED`**)
  - **Immutable Audit Log:** `['PACKAGE_CREATED', 'HUMAN_DECISION_REQUEST_MODIFICATIONS', 'HUMAN_DECISION_APPROVE']`
  - **Operational State Verification:** **`zero_operational_state_change=True`** (zero write APIs called; zero fault/service changes)
- **Reject Flow (`EXP_REJ_D6537D` / `WF_7FAE54A23A`):**
  - Package **`PKG_7882D08C0A`** → `REJECT` → `REJECTED` (**`NOT_EXECUTED`**)
  - **Immutable Audit Log:** `['PACKAGE_CREATED', 'HUMAN_DECISION_REJECT']`

---

## 3. Infrastructure & Clean Shutdown Verification

| Check | Result |
|---|---|
| Native 14-service startup (`scripts/run_full_stack.py`, incl. `:8020`) | **PASS** (`14/14` healthy) |
| Phase 9 health invariant (`GET :8020/remediation/health`) | `execution_enabled: false`, `execution_status_invariant: "NOT_EXECUTED"` |
| Vite proxy (`frontend/vite.config.ts`) | `/api/remediation` → `http://127.0.0.1:8020` |
| SQLite integrity (`agent_workflows.db`, `approval_packages.db`) | **`ok`** on both |
| Clean shutdown & orphan port check (`5173`, `8001`–`8007`, `8014`–`8020`) | **PASS** (`ALL_PORTS_CLEAR_BEFORE_REGRESSION`; zero orphans) |

---

## 4. Single-Run Full Regression & Build Verification

- **Pytest (Phases 1–9 + Agent Evidence Integration):**
  - Command: `.venv\Scripts\pytest.exe tests/phase1 tests/phase2 tests/phase3 tests/phase4 tests/phase5 tests/phase6 tests/phase7 tests/phase8 tests/phase9 -v`
  - Result: **`81 passed, 0 failed, 1 warning in 115.71s (0:01:55)`** — all `62/62` Phase 1–8 tests and all `19/19` Phase 9 + agent integration tests passed in **one single clean run**. The earlier transient `telemetry:8906` startup timeout did **not** recur.
  - Warning (pre-existing): `StarletteDeprecationWarning` (`httpx` with `starlette.testclient`).
- **Frontend Production Build (`cd frontend && npm run build`):**
  - Result: **PASS** (`tsc -b && vite build`, `1588 modules transformed`, `0` errors, **`2.46s`**).
- **Model SHA-256 Re-check:** `2309a28c185c182a176edc01f24385c87a1af340680db8f9fd8b15d5edb46915` (exact match).

---

## 5. Remaining Honest Scope Notes

- Live 3-sample `broker_backlog` transients still trigger Phase 5 `AMBIGUOUS_DIAGNOSIS` (correctly resulting in `ABSTAIN` → `BLOCKED_INELIGIBLE`, `NOT_EXECUTED`). Demonstrating `PENDING_HUMAN_APPROVAL` end-to-end uses the explicitly labeled `EVALUATION_FIXTURE` flow.
- `schema_corruption` retains the verified target discrepancy note (`producer` in `fault_injector/catalogue.py` vs. `schema_validator` in `INTERVENTION_CATALOGUE`).
- Phase 9 remains permanently non-executing (`NOT_EXECUTED`) even after human `APPROVE`; no autonomous remediation exists anywhere in TRACEWISE 3.0.
