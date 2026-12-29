# TRACEWISE 3.0 — Level 02 Validation Report

**Validation Date:** 2026-12-28  
**Workspace:** `d:\Projects\TRACEWISE-3.0-main`  
**Primary LLM Used:** **`qwen2.5:3b`** (default configured model; `llama3.2:3b` preserved untouched)  
**Verdict:** **LEVEL 02 IMPLEMENTATION VALIDATED (WITH DOCUMENTED LIMITATIONS)**

---

## 1. Automated Test & Build Results

| Suite | Command | Observed Result |
|---|---|---|
| **Artifact SHA-256 Integrity** | `artifacts/twin_v2/twin_fingerprint_model_v2.json` | **`2309a28c185c182a176edc01f24385c87a1af340680db8f9fd8b15d5edb46915`** (exact match; JSON identical) |
| **Phase 1–8 Regression Baseline** | `pytest tests/phase1..phase8 -v` | **`61 passed, 1 failed`** in full run (13/13 SHA-256 failures eliminated; 1 transient `telemetry:8906` 40s startup timeout) |
| **Transient Timeout Rerun** | `pytest tests/phase6/test_investigation_planner.py::test_connector_read_only_enforcement_and_live_platform -v` | **`1 passed`** (`13.81s`) → **`62/62` effective baseline pass** |
| **Phase 9 Remediation & Gate Suite** | `pytest tests/phase9 -v` | **`16 passed, 0 failed, 1 warning`** (`1.43s`) |
| **Frontend Production Build** | `cd frontend && npm run build` | **PASS** (`1588 modules transformed`, `0` errors, `5.62s`) |

*(Only warning across suites: pre-existing `StarletteDeprecationWarning` for `httpx` with `starlette.testclient`.)*

---

## 2. Phase 9 Requirement Coverage (`tests/phase9/test_remediation_approval.py`)

- **Eligible package generation** (`schema_corruption` → `INT_RESTORE_SCHEMA_CONFIG`): `PENDING_HUMAN_APPROVAL`, `NOT_EXECUTED`, all 21 fields populated, discrepancy note preserved, telemetry/simulation/LLM clearly separated.
- **All 15 fault hypotheses mapped deterministically** (`5` single + `10` pair); `INT_NEGATIVE_CONTROL_NOOP` and `INT_AGGRESSIVE_BROKER_FLUSH` strictly excluded.
- **Blocked/ineligible matrix (10/10 passed, HTTP 400 on attempted `APPROVE`):**
  - `AMBIGUOUS_DIAGNOSIS`, `UNKNOWN_OR_OUT_OF_MODEL`, `NORMAL_OPERATION`
  - `EVIDENCE_PROVENANCE_FAILURE`, `manifest_verified=False` (fail-closed fix verified), `integrity_valid=False`
  - `UNSAFE_INTERVENTION` / `UNSAFE_IN_SIMULATION`
  - `INT_AGGRESSIVE_BROKER_FLUSH`, `INT_NEGATIVE_CONTROL_NOOP`
  - Wrong-target mapping (`INT_INCREASE_BROKER_DRAIN` on `consumer_slowdown`)
- **Incomplete package (missing risks, validation, rollback):** `INCOMPLETE_PACKAGE`, `recommended_intervention=None`, HTTP 400 on attempted `APPROVE`.
- **Human decision flows:** `APPROVE` → `APPROVED_NOT_EXECUTED`, `REJECT` → `REJECTED`, `REQUEST_MODIFICATIONS` → `MODIFICATIONS_REQUESTED` → `APPROVE` (`NOT_EXECUTED` in every state).
- **SQLite immutability triggers:** `UPDATE` and `DELETE` on `approval_audit_log` physically raise `sqlite3.IntegrityError`.
- **Schema lock & AST isolation:** `execution_status != "NOT_EXECUTED"` raises `ValidationError`; zero imports of live write services, `fault_injector`, `ground_truth`, `httpx`, `requests`, or `subprocess` inside `tracewise/remediation/`.

---

## 3. Live Multi-Service Validation Results

### A. 14-Service Live Orchestrator Run (Default `qwen2.5:3b`)
- **Health Checks:** All **14/14** backend services (`8001`–`8007`, `8014`–`8020`) returned `HTTP 200` healthy.
  - `:8020/remediation/health`: `execution_enabled: false`, `execution_status_invariant: "NOT_EXECUTED"`.
  - `:8019/agents/health`: `ollama_connected: true`, `installed_models: ["qwen2.5:3b", "llama3.2:3b"]`, `default_model: "qwen2.5:3b"`.
- **Scenario 1 — Synthetic Fixture (`EXP_L02_FIXTURE_01`):**
  - 8-agent workflow (`qwen2.5:3b`) → Phase 5 `UNKNOWN_OR_OUT_OF_MODEL` → Coordinator `ABSTAIN` → Phase 9 **`PKG_720294E06E`** (`BLOCKED_INELIGIBLE`, `NOT_EXECUTED`).
- **Scenario 2 — Live Fault Injection (`EXP_8886CA4B03` / `WF_F75EB3C787`, `broker_backlog`):**
  - 8-agent workflow (`qwen2.5:3b`) → Coordinator `ABSTAIN` → Phase 9 **`BLOCKED_INELIGIBLE`**, `NOT_EXECUTED` → fault stopped & recovered (`COMPLETED`).
- **Scenario 3 — Authentic Singleton Fixture via 8 Agents (`EXP_EVL_1134_31134` / `WF_88514E3B65`, `PAIR::consumer_slowdown+schema_corruption`):**
  - **8/8** agents populated genuine `qwen2.5:3b` responses.
  - Phase 5: `ACCEPTED_KNOWN_DIAGNOSIS` (`PAIR::consumer_slowdown+schema_corruption`, `P=1.0`).
  - Phase 8: **`REHEARSAL_APPROVED`** (`INT_MULTI_COMPONENT_FIX`, `SAFE_IN_SIMULATION`, `consumer_latency_p99_ms__max -6950.15 ms`, `d=-138.10`) — confirming the fixed deterministic intervention mapper.
  - Phase 7: `DIAGNOSIS_NOT_SUPPORTED` (because `orchestrator.py` only committed `Q_BROKER_QUEUE`, classified `IRRELEVANT`, `TVD=0.0` for this pair fault) → Coordinator `REJECT` → Phase 9 **`PKG_5ED2DF4A3D`** (`BLOCKED_INELIGIBLE`, `NOT_EXECUTED`).

### B. Full Live HTTP Eligible Chain (`:8015 → :8017 → :8018 → :8020`)
Using `EXP_EVL_1134_31134`'s authentic supporting observations (`Q_CONSUMER_LAT`, `Q_VALIDATOR_ERR`, `Q_BROKER_DLQ`, `replay://...` provenance, fresh ID `EXP_EVL_1134_31134_L02`):
- **Phase 5 (`:8015`):** `ACCEPTED_KNOWN_DIAGNOSIS PAIR::consumer_slowdown+schema_corruption` (`P=1.0000`)
- **Phase 7 (`:8017`):** **`VERIFIED_DIAGNOSIS`** (`necessary_count=1`, `contributing_count=0`, immutable SHA-256 manifest committed)
- **Phase 8 (`:8018`):** **`REHEARSAL_APPROVED`** (`INT_MULTI_COMPONENT_FIX`, `SAFE_IN_SIMULATION`)
- **Phase 9 (`:8020`) Approved Package Flow:**
  - Created: **`PKG_20134B73DB`** → **`PENDING_HUMAN_APPROVAL`**, **`NOT_EXECUTED`**, discrepancy note present (`True`)
  - `REQUEST_MODIFICATIONS` → **`MODIFICATIONS_REQUESTED`**, **`NOT_EXECUTED`**
  - `APPROVE` → **`APPROVED_NOT_EXECUTED`**, **`NOT_EXECUTED`**
  - Immutable Audit Log: `['PACKAGE_CREATED', 'HUMAN_DECISION_REQUEST_MODIFICATIONS', 'HUMAN_DECISION_APPROVE']`
- **Phase 9 (`:8020`) Rejected Package Flow:**
  - **`PKG_83AA274770`**, `REJECT` → **`REJECTED`**, **`NOT_EXECUTED`**

---

## 4. Database Integrity & Clean Shutdown

- `data/local_runtime/agent_workflows.db`: `PRAGMA integrity_check` → **`ok`**
- `data/local_runtime/approval_packages.db`: `PRAGMA integrity_check` → **`ok`**
- All launched service processes terminated cleanly; **zero orphan listeners** on `5173`, `8001`–`8007`, `8014`–`8020`.

---

## 5. Documented Limitations for Hackathon Demo Disclosure

1. **Agentic Evidence Selection Scope (`orchestrator.py`):** The 8-agent orchestrator currently commits only `Q_BROKER_QUEUE` to Phase 7. For faults where `broker_pending_count` is `IRRELEVANT` (such as `PAIR::consumer_slowdown+schema_corruption`), Phase 7 rightly returns `DIAGNOSIS_NOT_SUPPORTED` and Phase 9 blocks the package. Committing fault-relevant Phase 6 read-only evidence records (e.g., `Q_CONSUMER_LAT`, `Q_VALIDATOR_ERR`, `Q_BROKER_DLQ`) is a clean optional enhancement for the live 8-agent demo.
2. **Legacy Manual UI Fallback (`App.tsx:626`):** The older manual `EvidenceView` button still passes `source_id: "broker-01"` (outside the agentic & Phase 9 flows).
3. **`schema_corruption` Target Discrepancy:** Preserved and surfaced verbatim in both `/remediation/catalogue-mapping` and generated approval packages.
4. **Live Browser Interactive Click-Through:** Frontend build passed (`tsc -b && vite build`), and Phase 9 API flows were verified live over HTTP; an interactive browser walkthrough with the Vite dev server is recommended during hackathon rehearsal.
