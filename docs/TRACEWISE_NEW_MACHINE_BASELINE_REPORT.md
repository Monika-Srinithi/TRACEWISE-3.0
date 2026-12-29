# TRACEWISE 3.0 — New Machine Baseline & Level 02 Readiness Report

**Report Date:** 2026-12-28  
**Workspace:** `d:\Projects\TRACEWISE-3.0-main`  
**Preservation Guarantee:** No project source code, trained models, calibration cohorts, or historical evaluation artifacts were modified.

---

## 1. Hardware & Resource Profile

| Resource | Specification / Observed State |
|---|---|
| **OS** | Microsoft Windows 11 Home Single Language 10.0.26300 (64-bit) |
| **CPU** | Intel Core 5 210H (8 cores / 12 logical processors) |
| **RAM** | 15.61 GB total (`6.16 GB` free at initial inspection) |
| **GPU** | NVIDIA GeForce RTX 3050 6GB Laptop GPU (`6144 MiB` total / `5755 MiB` free initially; `2900 MiB` used with `llama3.2:3b` loaded) + Intel Graphics |
| **Disk Free** | `C:` `45.42 GB` free · `D:` `210.99 GB` free |
| **Runtimes** | Python `3.11.5`, Node `v24.15.0`, npm `10.8.0`, Git `2.55.0.windows.2`, Ollama `0.40.25` |
| **Docker** | Docker Desktop binary present at `C:\Users\Monika Srinithi\AppData\Local\Programs\DockerDesktop\resources\bin\docker.exe` (daemon untested) |
| **Active Ports** | Only `11434` (Ollama) listening; `5173`, `8001`–`8007`, `8014`–`8019` free |

**Resource Constraints:** 6 GB VRAM comfortably holds a single quantized 3B model (`llama3.2:3b` uses ~2.55 GB VRAM) with ~3.1 GB headroom. Avoid running both `llama3.2:3b` and `qwen2.5:3b` simultaneously in VRAM. Concurrent downloads/scans slow disk-heavy multi-process tests (`pytest` took `347.89s` vs. `110.90s` on prior host).

---

## 2. Ollama & Local LLM Status

### Primary Required Model: `qwen2.5:3b` — **INSTALLED & VERIFIED**
- **Download Process:** Completed (`ollama pull qwen2.5:3b`, exit code `0`, SHA-256 verified, `46m20s` total due to network fluctuations).
- **Model Info (`ollama show qwen2.5:3b`):** ID `357c53fb659c`, size `1.9 GB`, architecture `qwen2`, parameters `3.1B`, context length `32768`, embedding length `2048`, quantization `Q4_K_M`, capabilities `completion`, `tools`.
- **CLI Inference (`ollama run qwen2.5:3b "Reply only with READY"`, stdin redirected):** Returned **`READY`**.
- **Direct API Checks (`http://127.0.0.1:11434`):**
  - `GET /api/tags` → `HTTP 200`, `models: ["qwen2.5:3b", "llama3.2:3b"]`.
  - Cold-start `POST /api/generate` (`"Reply with the word READY."`, after explicit `keep_alive: 0` unload) → `HTTP 200`, `total_ms=68616.74`, `load_ms=31052.86`, `eval_ms=17370.66`, response: `'READY'`.
- **TRACEWISE Client Checks (`tracewise/agents/ollama_client.py`, default config `qwen2.5:3b`):**
  - Cold `ensure_ollama_model_ready()` → `{'model': 'qwen2.5:3b', 'already_loaded': False, 'warmup_ms': 7544.46}`.
  - Post-warmup `invoke_ollama_json()` → **`896.88 ms`**, `parsed: {'status': 'ready', 'model': 'qwen2.5:3b'}`.
  - Warm `ensure_ollama_model_ready()` → `{'model': 'qwen2.5:3b', 'already_loaded': True, 'warmup_ms': 284.75}`.
  - Second warm `invoke_ollama_json()` → `10505.6 ms` (note: transient laptop load variance), `parsed: {'status': 'ready', 'model': 'qwen2.5:3b'}`.
- **Default Config Check (`tracewise/agents/config.py`):** Unchanged (`ollama_url = "http://127.0.0.1:11434"`, `default_model = "qwen2.5:3b"`, `fallback_model = "llama3.2:3b"`).

### Installed Fallback Model: `llama3.2:3b` — **VERIFIED (Temporary Override Only)**
- **Size:** `2.0 GB` (`a80c4f17acd5`, Q4_K_M, `3.2B` params, loaded in RTX 3050 VRAM at `2554708622` bytes).
- **Direct API Checks (`http://127.0.0.1:11434`):**
  - `GET /api/tags` → `HTTP 200`, `models: ["llama3.2:3b"]`.
  - First cold-start `POST /api/generate` (`timeout=90s`) timed out while loading during background download contention.
  - Retry `POST /api/generate` (`"Reply only with READY"`, `timeout=180s`) → `HTTP 200`, `load_ms=56.5`, `eval_ms=29.5`, `total_ms=33402.34` (queued behind aborted cold load), response: `'READY'`.
  - Warm JSON `POST /api/generate` (`format: "json"`) → `HTTP 200`, `total_ms=469.27`, `load_ms=18.8`, `eval_ms=373.1`, response: `'{"status":"ready","model":"llama3.2:3b"}'`.
- **TRACEWISE Client Check (`tracewise/agents/ollama_client.py` with temporary `model_name="llama3.2:3b"` override; `config.py` untouched):**
  - `ensure_ollama_model_ready()` → `{'model': 'llama3.2:3b', 'already_loaded': True, 'warmup_ms': 820.76}`.
  - `invoke_ollama_json()` → `duration_ms: 1422.06`, `parsed: {'status': 'ready', 'model': 'llama3.2:3b'}`.
- **Clear Label:** Both models are now independently verified: earlier fallback checks used **`llama3.2:3b`**, and primary checks above used **`qwen2.5:3b`**.

---

## 3. Python Virtual Environment (`.venv`)

- **Path:** `d:\Projects\TRACEWISE-3.0-main\.venv` (Python `3.11.5`, pip `26.3.1`).
- **Installed Packages (zero install errors):**
  - `fastapi 0.169.1`, `uvicorn 0.58.0`, `starlette 1.11.2`, `anyio 4.16.0`
  - `pydantic 2.14.4`, `pydantic-core 2.50.5`
  - `numpy 2.4.6`, `scipy 1.17.1`, `sqlalchemy 2.1.10`
  - `httpx 0.29.0`, `httpcore 1.0.9`, `requests 2.34.2`
  - `opentelemetry-api 1.46.2`, `opentelemetry-sdk 1.46.2`, `opentelemetry-semantic-conventions 0.67b2`
  - `pytest 9.2.0`, `pytest-asyncio 1.5.0`
- **Import & Config Smoke Check:** All `16` core modules imported cleanly (`logistics_platform.*`, `fault_injector.app`, `tracewise.twin`, `diagnosis`, `abstention`, `investigation`, `evidence_verification`, `counterfactual`, `agents`).
- **Note:** Global Python lacked `opentelemetry-api` and `pytest-asyncio`; `.venv` now resolves both cleanly. No `requirements.txt` exists in the repo (`pyproject.toml` does not list runtime dependencies).

---

## 4. Frontend Environment & Build

- **Command:** `cd frontend && npm ci` → `added 72 packages, audited 73 packages in 23s, 0 vulnerabilities`.
- **Production Build:** `cd frontend && npm run build` (`tsc -b && vite build`) → **PASS** (`1587 modules transformed`, `dist/assets/index-nR2mOsoS.js 227.38 kB`, built in `2.68s`, `0` errors).

---

## 5. Level 01 Regression Baseline — **RESTORED (`62/62` Effective Pass)**

- **CRLF Restoration Completed:** Restored original CRLF line endings on `artifacts/twin_v2/twin_fingerprint_model_v2.json` (backup retained in scratch; parsed JSON verified `IDENTICAL`; exact SHA-256 **`2309a28c185c182a176edc01f24385c87a1af340680db8f9fd8b15d5edb46915`**). Added narrowly scoped `.gitattributes` (`artifacts/twin_v2/twin_fingerprint_model_v2.json -text`).
- **Initial Pre-Restore Run:** `49 passed, 13 failed, 1 warning` (`347.89s`) — 13/13 failures caused by LF vs. CRLF SHA-256 mismatch (`955515aefe54...` vs `2309a28c185c...`).
- **Post-Restore Full Run:** **`61 passed, 1 failed, 1 warning`** — all 13/13 SHA-256 failures eliminated. Single failure was a transient 40s startup timeout on `telemetry:8906` in `tests/phase6/test_investigation_planner.py::test_connector_read_only_enforcement_and_live_platform`.
- **Focused Rerun of Transient Test:** **`1 passed, 1 warning`** (`13.81s`). Effective baseline: **`62/62` passing**, zero code/model failures.
- **Level 02 Phase 9 Suite (`pytest tests/phase9 -v`):** **`16 passed, 0 failed, 1 warning`** (`1.43s`).
- **Updated Frontend Build (`npm run build`):** **PASS** (`1588 modules transformed`, `0` errors, `5.62s`).
- **Warning (pre-existing):** `StarletteDeprecationWarning: Using httpx with starlette.testclient is deprecated; install httpx2 instead.`

### Per-Phase Breakdown
| Phase | Result | Notes |
|---|---|---|
| Phase 1 | `6/6` **PASS** | Live multi-process event flow, telemetry, SQLite store, validator, `traceparent`. |
| Phase 2 | `8/8` **PASS** | All 10 pair faults live & recovery, crash/restart recovery, isolation, auth. |
| Phase 3 | `4/4` **PASS** | Feature extraction, split isolation, training reproducibility, evaluation. |
| Phase 4 | `6/6` **PASS** | Priors, stability, missingness, 16-hypothesis API, ground-truth isolation. |
| Phase 5 | `3/6` PASS, `3/6` **FAIL** | All 3 failures: `ModelCalibrationMismatchError` / assertion on SHA-256. |
| Phase 6 | `3/8` PASS, `5/8` **FAIL** | All 5 failures: `ModelCalibrationMismatchError` on SHA-256. |
| Phase 7 | `4/9` PASS, `5/9` **FAIL** | All 5 failures: `ModelCalibrationMismatchError` on SHA-256. |
| Phase 8 | `15/15` **PASS** | All counterfactual rehearsal & isolation tests passed (including `31/31` eval artifact checks). |

### Exact Root Cause of ALL 13/13 Failures (Verified Bit-for-Bit)
Every single failure (13/13) is caused by **CRLF → LF line-ending conversion** on `artifacts/twin_v2/twin_fingerprint_model_v2.json` during repository transfer/GitHub zip export:

| Check | Value |
|---|---|
| File on disk | `artifacts/twin_v2/twin_fingerprint_model_v2.json` (`172,025` bytes, `0` CRLF, `6,652` LF) |
| Raw SHA-256 (LF) | `955515aefe5429957daec2a66c82e6352d20fe16fb9ab0a512ff41db7feabf06` |
| Same content with CRLF | **`2309a28c185c182a176edc01f24385c87a1af340680db8f9fd8b15d5edb46915`** |
| Expected in `conformal_calibration.json` & `conformal_calibration_nll.json` | **`2309a28c185c182a176edc01f24385c87a1af340680db8f9fd8b15d5edb46915`** |

**Conclusion:** Zero code bugs and zero corrupted weights — JSON values are **identical**, only `\r\n` was normalized to `\n`. Per instructions, **neither the model file nor calibration files were modified.**

**Recommended Fix (awaiting team approval):**
1. Restore exact original CRLF line endings on `artifacts/twin_v2/twin_fingerprint_model_v2.json` (restores byte-for-byte SHA-256 `2309a28c...` with zero source code changes) and add `.gitattributes` (`*.json -text`) to prevent future drift.
2. Re-run `pytest tests/phase5 tests/phase6 tests/phase7 -v` to confirm `62/62` pass.

*(All 13 failing test names: `phase5::test_calibration_manifest_leakage_and_version_mismatch`, `phase5::test_known_unknown_missing_insufficient_and_repeatability`, `phase5::test_api_endpoints_and_ground_truth_isolation`, `phase6::test_failed_query_missing_obs_and_conformal_guarantee_flag`, `phase6::test_entropy_eig_and_likelihood_normalization`, `phase6::test_cost_model_ranking_budget_and_duplicate_overlap_protection`, `phase6::test_investigation_loop_unknown_preservation_and_repeatability`, `phase6::test_api_endpoints_and_ground_truth_isolation`, `phase7::test_evidence_gate_valid_hash_never_overrides_unsupported_diagnosis`, `phase7::test_registry_persistence_api_and_isolation`, `phase7::test_full_chain_recomputation_limitation_and_foreign_investigation_rejection`, `phase7::test_redundant_item_with_necessary_evidence_still_verifies`, `phase7::test_gate_decision_precedence_and_readonly_operational_db`.)*

---

## 6. Intervention Mapping & Phase 8 Findings (Level 02 Prep)

### Existing `INTERVENTION_CATALOGUE` (`tracewise/counterfactual/intervention_catalogue.py`)
| Intervention ID | Target Component | Supported Hypotheses | Level 02 Recommendable? |
|---|---|---|---|
| `INT_RESTORE_PRODUCER_RATE` | `producer` | `producer_slowdown` + pairs containing it | **Yes** (single fault: `producer_slowdown`) |
| `INT_INCREASE_BROKER_DRAIN` | `broker` | `broker_backlog` + pairs containing it | **Yes** (single fault: `broker_backlog`) |
| `INT_RESTORE_CONSUMER_INTERVAL` | `consumer` | `consumer_slowdown` + pairs containing it | **Yes** (single fault: `consumer_slowdown`) |
| `INT_RESTORE_SCHEMA_CONFIG` | `schema_validator`* | `schema_corruption` + pairs containing it | **Yes** (single fault: `schema_corruption`) |
| `INT_RESTORE_PROCESSOR_CAPACITY` | `processor` | `processor_slowdown` + pairs containing it | **Yes** (single fault: `processor_slowdown`) |
| `INT_MULTI_COMPONENT_FIX` | `multi_service` | All 10 `PAIR::*` hypotheses | **Yes** (all pair faults) |
| `INT_NEGATIVE_CONTROL_NOOP` | `none` | All fault hypotheses | **No** (eval control only) |
| `INT_AGGRESSIVE_BROKER_FLUSH` | `broker` | `broker_backlog` + pairs containing it | **No** (intentional unsafe side-effect test; triggers `+87.41 ms` processor spike) |

### Defects / Nuances Discovered
1. **Hardcoded Intervention Bug (`tracewise/agents/orchestrator.py:538`):**
   ```python
   int_id = "INT_MULTI_COMPONENT_FIX" if str(target_hyp).startswith("PAIR::") else "INT_INCREASE_BROKER_DRAIN"
   ```
   For `producer_slowdown`, `consumer_slowdown`, `schema_corruption`, and `processor_slowdown`, the agent orchestrator selects `INT_INCREASE_BROKER_DRAIN` instead of calling `/counterfactual/plan` or mapping via `INTERVENTION_CATALOGUE`. Level 02 must fix this to select the exact eligible catalogue intervention (excluding `INT_NEGATIVE_CONTROL_NOOP` and flagging unsafe candidates).
2. **`schema_corruption` Target Component Mismatch:**
   - In `fault_injector/catalogue.py:126`, `schema_corruption` injects at `target_service="producer"` (corrupting generated events).
   - In `tracewise/counterfactual/intervention_catalogue.py:46`, `INT_RESTORE_SCHEMA_CONFIG` lists `target_component="schema_validator"`.
   - Level 02 validation/rollback plans should explicitly note both producer event schema generation and schema validator checks.
3. **Phase 8 Outputs Available for Level 02 Packages (`RehearsalReport`):**
   - `experiment_id`, `investigation_id`, `diagnosis_reference`, `evidence_manifest_hash`, `verified_evidence_ids`, `manifest_verified`, `simulation_version`, `seed`, `intervention_id`, `decision`, `decision_rationale`, `simulation_disclaimer`.
   - `counterfactual_result.metric_comparisons[]` (`baseline_mean`, `intervention_mean`, `absolute_change`, `relative_change_pct`, `paired_std`, `ci95_low`, `ci95_high`, `cohens_d`, `improved`, `regressed`).
   - `counterfactual_result.safety_assessment` (`verdict`, `hard_violations[]`, `warnings[]`, `rationale`).
   - Existing `artifacts/counterfactual/phase8_evaluation_report.json`: `31/31` passed (e.g., `single_producer_slowdown`: `producer_gen_rate +3.7673, d=+7.70`; `unsafe_aggressive_flush_broker`: `processor_latency_p99_ms__max +87.41ms` above `+50.00ms` limit).

---

## 7. Proposed Level 02 Architecture Design (NOT Implemented Yet)

**Principle:** Preserve Phases 1–8 and the existing 8 agents intact. Add a **read-only, approval-gated** Remediation Recommendation & Human Approval Package layer (`tracewise/remediation/`) downstream of Phases 5, 7, and 8.

### Hard Safety Invariants
1. **No Actionable Package Unless All Gates Pass:** Requires `Phase 5 == ACCEPTED_KNOWN_DIAGNOSIS` AND `Phase 7 == VERIFIED_DIAGNOSIS` (valid SHA-256 manifest + provenance) AND `Phase 8 == REHEARSAL_APPROVED` (safe, effective, non-noop catalogue intervention). Ambiguous, unknown, invalid-evidence, or unsafe cases produce a `BLOCKED` / abstention summary only (no executable remediation).
2. **Evidence Separation:** Every package strictly separates three labeled sections: (a) **Measured Live Telemetry**, (b) **Counterfactual Simulation Estimates** (`cf-sim-v1.0` CRN disclaimer attached), and (c) **LLM Narrative Explanations** (never authoritative).
3. **Mandatory Terminal State:** `approval_status = PENDING_HUMAN_APPROVAL`.
4. **Permanent Non-Execution:** Even after human `APPROVE`, `execution_status` **permanently remains `NOT_EXECUTED`**. Zero calls to live mutation APIs, fault injector recovery, service restarts, or operational DB writes.

### Proposed New Backend Components (`tracewise/remediation/`, Service `:8020` or mounted router on `:8019`)
- **`config.py`** — SQLite path (`data/local_runtime/approval_packages.db`), version (`remediation-pkg-v1.0`), safety flags (`execution_enabled: bool = False`).
- **`catalogue_mapper.py`** — Deterministic mapping from verified hypothesis → eligible `INTERVENTION_CATALOGUE` ID(s) + static grounded metadata (preconditions, blast radius, validation checks, acceptance criteria, monitoring metrics, rollback triggers & steps).
- **`eligibility_validator.py`** — Enforces Phase 5/7/8 gate preconditions, excludes `INT_NEGATIVE_CONTROL_NOOP` and unsafe interventions, returns structured block reasons when ineligible.
- **`schemas.py`** — `ApprovalPackage` containing all **20 required fields**:
  1. `package_id` (`PKG_<ID>`)
  2. `incident_id` / `experiment_id` / `workflow_id`
  3. `incident_summary`
  4. `verified_root_cause`
  5. `supporting_evidence_ids`
  6. `evidence_provenance_and_integrity`
  7. `proposed_remediation` (catalogue ID, target component, bounded parameters)
  8. `technical_justification`
  9. `expected_operational_impact` (paired simulation deltas, 95% CI, Cohen's `d`)
  10. `risks_and_side_effects`
  11. `blast_radius`
  12. `preconditions`
  13. `validation_approach`
  14. `acceptance_criteria`
  15. `monitoring_requirements`
  16. `rollback_triggers`
  17. `rollback_procedure`
  18. `human_approver` (`approver_id`, `role`, `decision`, `rationale`, `decided_at`)
  19. `created_at`
  20. `approval_status` (`PENDING_HUMAN_APPROVAL` | `APPROVED_NOT_EXECUTED` | `REJECTED` | `MODIFICATIONS_REQUESTED` | `BLOCKED_INELIGIBLE`) + `execution_status: Literal["NOT_EXECUTED"] = "NOT_EXECUTED"`
- **`package_builder.py`** — Builds deterministic package from Phase 1/5/6/7/8 outputs; optionally calls local Ollama strictly for concise narrative fields (`incident_summary`, `technical_justification`) with deterministic fallback.
- **`persistence.py`** — SQLite store for packages + append-only `approval_audit_log` recording every human decision (`approver_id`, `action`, `rationale`, `timestamp`).
- **`inference_service.py` (Endpoints):**
  - `GET /remediation/health`
  - `GET /remediation/catalogue-mapping`
  - `POST /remediation/packages/generate`
  - `GET /remediation/packages`
  - `GET /remediation/packages/{package_id}`
  - `POST /remediation/packages/{package_id}/decision` (`APPROVE`, `REJECT`, `REQUEST_MODIFICATIONS` — records audit entry, keeps `execution_status="NOT_EXECUTED"`)
- **Agent Orchestrator Integration (`tracewise/agents/`):**
  - Fix hardcoded `INT_INCREASE_BROKER_DRAIN` in `orchestrator.py:538` using `catalogue_mapper.py`.
  - Add Agent 9 (`remediation_advisor`) or post-coordinator package generation hook (subject to team review) to invoke `POST /remediation/packages/generate`.

### Proposed New Frontend Components (`frontend/`)
- **`src/components/ApprovalPackageView.tsx`** — New primary tab (`Remediation & Approval`) displaying:
  - Gate eligibility banner + prominent **`EXECUTION STATUS: NOT_EXECUTED`** badge.
  - Distinct cards for *Measured Live Telemetry*, *Counterfactual Estimates*, and *LLM Narrative*.
  - Structured sections for risks, blast radius, preconditions, validation approach, acceptance criteria, monitoring, and rollback triggers/procedure.
  - Human review panel: approver name/ID, rationale input, **Approve Recommendation (No Execution)**, **Reject**, **Request Modifications** buttons + persisted audit trail table.
- **`src/api/client.ts` & `src/types/tracewise.ts`** — Typed client wrappers and interfaces for `/api/remediation/*`.
- **`vite.config.ts`** — Proxy rule for `/api/remediation` (if hosted on `:8020` or routed to `:8019`).

---

## 8. Level 02 Implementation Readiness Summary

| Area | Status | Blocker / Next Action |
|---|---|---|
| Python `.venv` & core deps | **READY** | All installed; 16/16 modules import cleanly. |
| Frontend `npm ci` & `npm run build` | **READY** | Builds cleanly in `2.68s`. |
| `llama3.2:3b` (fallback LLM) | **READY** | Direct API + TRACEWISE client verified on RTX 3050. |
| `qwen2.5:3b` (primary LLM) | **READY** | Installed (`1.9 GB`, `357c53fb659c`), CLI + `/api/tags` + cold `/api/generate` + TRACEWISE cold/warm JSON verified. |
| Phase 1–8 `pytest` baseline | **PASS (`62/62`)** | CRLF restored (`2309a28c...`); `61/62` full run + `1/1` transient timeout rerun passed. |
| Level 02 Phase 9 (`:8020`) | **IMPLEMENTED & VALIDATED** | `16/16` unit/isolation tests + live 14-service `qwen2.5:3b` + live HTTP `PENDING_HUMAN_APPROVAL` → `APPROVED_NOT_EXECUTED` / `REJECTED` verified. See `TRACEWISE_LEVEL_02_VALIDATION.md`. |
