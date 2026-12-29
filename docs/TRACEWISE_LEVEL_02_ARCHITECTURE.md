# TRACEWISE 3.0 — Level 02 Architecture
## Remediation Recommendation and Human Approval Gate (Phase 9)

**Version:** `remediation-pkg-v1.0`  
**Service:** `tracewise/remediation/` on dedicated port **`8020`** (`http://127.0.0.1:8020`)  
**Status:** Implemented & verified (non-executing)  
**Hackathon Stage:** Level 02 — Complete Solution (IITM FedEx SMART Center Hackathon 2027)

---

## 1. Design Goal

Extend the validated Level 01 platform (Phases 1–8 + 8-agent Ollama orchestrator on `:8019`) with a deterministic, evidence-gated **Remediation Recommendation and Human Approval Package** service (`Phase 9` on `:8020`).

The system **never applies remediation automatically**. Every actionable recommendation terminates at **`PENDING_HUMAN_APPROVAL`**, and even after human `APPROVE`, **`execution_status` permanently remains `NOT_EXECUTED`**.

---

## 2. End-to-End Architecture (14 Backend Services + Vite UI)

```mermaid
flowchart LR
    subgraph L1["Level 01 Platform & Core (Preserved)"]
        P1["Phase 1 Logistics (:8001–:8006)"]
        P2["Phase 2 Fault Injector (:8007)"]
        P4["Phase 4 Bayes (:8014)"]
        P5["Phase 5 Conformal Gate (:8015)"]
        P6["Phase 6 EIG Planner (:8016)"]
        P7["Phase 7 Evidence Gate (:8017)"]
        P8["Phase 8 CRN Rehearsal (:8018)"]
        AG["8-Agent Orchestrator (:8019, qwen2.5:3b)"]
    end

    subgraph L2["Level 02 Extension (New — Non-Executing)"]
        P9["Phase 9 Remediation & Approval Gate (:8020)"]
        DB[("approval_packages.db\n(SQLite WAL + Immutable Audit Triggers)")]
        UI["ApprovalPackageView.tsx (:5173)"]
    end

    P1 & P2 --> P4 --> P5 --> P6 --> P7 --> P8
    AG -->|"Deterministic Catalogue Mapping\n(no hardcoded broker drain)"| P8
    AG -->|"POST /remediation/packages/generate"| P9
    P9 --> DB
    UI <-->|"/api/remediation/*"| P9
    UI --- GATE["STOP: PENDING_HUMAN_APPROVAL\nexecution_status = NOT_EXECUTED"]
```

---

## 3. Hard Safety Invariants (Enforced in Deterministic Backend Code)

1. **Zero Live Execution:** `tracewise/remediation/` contains **zero** imports of `fault_injector`, `ground_truth`, `logistics_platform.producer_api/broker/consumer/schema_validator/processor`, `httpx`, `requests`, or `subprocess` (verified by AST test). `RemediationConfig.execution_enabled = False`.
2. **Schema-Level `NOT_EXECUTED` Lock:** Pydantic `@field_validator("execution_status")` rejects any value other than `"NOT_EXECUTED"`.
3. **Database-Level `NOT_EXECUTED` & Immutability:**
   - SQLite `CHECK (execution_status = 'NOT_EXECUTED')` on both `approval_packages` and `approval_audit_log`.
   - SQLite `BEFORE UPDATE` and `BEFORE DELETE` triggers raise `ABORT` on `approval_audit_log`.
4. **Authoritative Gate Precedence (Fail-Closed):**
   An actionable package (`PENDING_HUMAN_APPROVAL`) is generated **only** if ALL four hold:
   - Phase 5: `diagnosis_status == "ACCEPTED_KNOWN_DIAGNOSIS"` (non-normal, non-unknown singleton)
   - Phase 7: `evidence_gate_decision == "VERIFIED_DIAGNOSIS"`, `id_all_valid=True`, `provenance_all_verified=True`, `integrity_valid=True`, and verified manifest hash
   - Phase 8: `rehearsal_report.decision == "REHEARSAL_APPROVED"`, `manifest_verified=True`, `safety_verdict == "SAFE_IN_SIMULATION"`
   - Deterministic catalogue mapping matches `accepted_hypothesis` (excludes `INT_NEGATIVE_CONTROL_NOOP` and `INT_AGGRESSIVE_BROKER_FLUSH`).
   Any failure yields `BLOCKED_INELIGIBLE` (with `recommended_intervention = None`); missing risk/validation/rollback sections yield `INCOMPLETE_PACKAGE`.
5. **No Bypass Approval:** `POST /remediation/packages/{id}/decision` rejects `APPROVE` with `HTTP 400` on `BLOCKED_INELIGIBLE` or `INCOMPLETE_PACKAGE` packages.

---

## 4. Deterministic Intervention Mapping & `schema_corruption` Discrepancy

| Fault Hypothesis | Eligible Phase 8 Intervention ID | Target Component |
|---|---|---|
| `producer_slowdown` | `INT_RESTORE_PRODUCER_RATE` | `producer` |
| `broker_backlog` | `INT_INCREASE_BROKER_DRAIN` | `broker` |
| `consumer_slowdown` | `INT_RESTORE_CONSUMER_INTERVAL` | `consumer` |
| `schema_corruption` | `INT_RESTORE_SCHEMA_CONFIG` | `schema_validator`* |
| `processor_slowdown` | `INT_RESTORE_PROCESSOR_CAPACITY` | `processor` |
| All 10 `PAIR::*` faults | `INT_MULTI_COMPONENT_FIX` | `multi_service` |

**Explicitly Excluded Interventions:**
- `INT_NEGATIVE_CONTROL_NOOP` (zero-change evaluation control)
- `INT_AGGRESSIVE_BROKER_FLUSH` (unsafe side-effect test: `+87.41 ms` processor spike in Phase 8)

**\*Documented `schema_corruption` Target Discrepancy:**  
Phase 2 `fault_injector/catalogue.py` injects `schema_corruption` at `target_service="producer"` (corrupting generated shipment events), whereas Phase 8 `INTERVENTION_CATALOGUE` defines `INT_RESTORE_SCHEMA_CONFIG` with `target_component="schema_validator"`. Level 02 preserves this discrepancy verbatim in `catalogue_discrepancy_note` and requires human review, validation, and rollback to cover **both** `producer` event generation and `schema_validator` enforcement.

---

## 5. Evidence Provenance Separation in `ApprovalPackage`

Every package stores **21 required fields** and strictly separates three distinct information sources:
1. **`measured_telemetry`** — labeled `MEASURED_LIVE_TELEMETRY` or `EVALUATION_FIXTURE` (samples, anomalies, Phase 6 read-only query outputs).
2. **`expected_impact`** — explicitly labeled `ESTIMATED FROM ISOLATED TWIN SIMULATION (cf-sim-v1.0 CRN)` with paired deltas, 95% CIs, Cohen's `d`, and safety verdict.
3. **`llm_narrative`** — explicitly marked `authoritative: false` with model name (`qwen2.5:3b`) and explanatory disclaimer.

---

## 6. API Surface (`http://127.0.0.1:8020`)

| Method | Endpoint | Responsibility |
|---|---|---|
| `GET` | `/remediation/health` | Service health + `execution_enabled: false` invariant |
| `GET` | `/remediation/catalogue-mapping` | Eligible mappings, exclusions, discrepancies, full catalogue |
| `POST` | `/remediation/packages/generate` | Validate gates & completeness, persist package + audit event |
| `GET` | `/remediation/packages` | List persisted packages (newest first) |
| `GET` | `/remediation/packages/{package_id}` | Retrieve full 21-field package |
| `GET` | `/remediation/packages/{package_id}/audit` | Retrieve immutable append-only audit trail |
| `POST` | `/remediation/packages/{package_id}/decision` | Record `APPROVE` / `REJECT` / `REQUEST_MODIFICATIONS` (`NOT_EXECUTED`) |
