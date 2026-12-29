# TRACEWISE 3.0 — Round 2 Final Demo & Mathematical Audit

**Audit Date:** 2026-12-28  
**Workspace:** `d:\Projects\TRACEWISE-3.0-main`  
**Model Artifact Integrity:** `artifacts/twin_v2/twin_fingerprint_model_v2.json` SHA-256 = **`2309a28c185c182a176edc01f24385c87a1af340680db8f9fd8b15d5edb46915`** (unmodified).  
**Primary LLM:** **`qwen2.5:3b`** (`llama3.2:3b` preserved untouched).  
**Release Freeze Verdict:** **FROZEN & READY WITH DOCUMENTED HONEST LIMITATIONS**

---

## 1. Mathematical & Safety Audit (Tasks 2–4)

### A. Remediation Tournament (`tracewise/remediation/tournament.py`)
- **Identical baseline & CRN seeds:** Verified — single `baseline_outcome` generated over `[seed, seed+1, ..., seed+N-1]` and reused across every candidate; `test_tournament_matched_seeds_safety_veto_and_pareto` confirms identical `baseline_metrics` and exact repeatability.
- **Compatible parameters & Phase 8 safety veto:** Candidates drawn strictly from `INTERVENTION_CATALOGUE`; hard safety violations (`UNSAFE_IN_SIMULATION`) and `EXCLUDED_INTERVENTIONS` strictly veto eligibility and Pareto membership.
- **Pareto Trade-Off Honesty (Updated):** Both `INT_INCREASE_BROKER_DRAIN@1.0` (`benefit=0.4628, risk=0.4805, unc=0.2248, cost=1.5`) and `INT_INCREASE_BROKER_DRAIN@0.5` (`benefit=0.2314, risk=0.1043, unc=0.1124, cost=1.5`) are non-dominated **Pareto-optimal** trade-offs. UI labels updated from `WINNER` to **`POLICY DEFAULT`** / **`PARETO OPTIMAL`**, and both backend rationale and `ArenaView.tsx` explicitly state that neither is universally mathematically superior and **final selection belongs to the human reviewer** under the stated deterministic tie-break policy.

### B. Rollback Readiness (`tracewise/remediation/rollback_simulator.py`)
- Forward intervention is isolated on cloned `SimulationState`; restoration reverts to `baseline_state` under matched CRN seeds and checks residual deviations against Phase 8 envelopes.
- Verified statuses: `ROLLBACK_VERIFIED_IN_SIMULATION`, `ROLLBACK_FAILED` (`+91.00 ms` residual on `INT_AGGRESSIVE_BROKER_FLUSH`), `ROLLBACK_UNVERIFIED`, `PLAN_ONLY`.
- Explicitly labeled as **stateless CRN Gaussian twin simulation ONLY** — NOT production rollback validation.

### C. Assurance Passport (`tracewise/remediation/assurance_passport.py`)
- Canonical `canon-v1.0` SHA-256 hash covers all deterministic package facts (excludes non-authoritative `llm_narrative` and mutable review fields).
- Human approvals bind `bound_passport_hash = passport_hash`; stale `expected_passport_hash` returns **`HTTP 409 Conflict`**.
- Technical edits via `POST /remediation/packages/{id}/modify` recompute hash, invalidate prior approval (`approval_invalidated=True`, reset to `PENDING_HUMAN_APPROVAL`, `human_approver=None`), and append immutable `APPROVAL_INVALIDATED_PACKAGE_MODIFIED`.
- Direct SQLite row tampering is detected by `GET /remediation/packages/{id}/verify-passport`.
- **Threat-Model Honesty:** Protects against accidental drift and partial record/hash mismatches under local SQLite anchoring — does **not** claim resistance to a full local administrator/root compromise.

---

## 2. Two Complete Separately Labelled Demonstrations (`qwen2.5:3b`, 14 Live Services)

### Scenario A — Fresh `LIVE_OPERATIONAL` Fault (NOT a fixture)
- **Experiment / Workflow:** `EXP_E1CF4EEB22` / `WF_E3AF8542A4` (`broker_backlog`, `visibility_delay_sec=2.2`, `seed=9927`)
- **Agents:** `8/8` genuine `qwen2.5:3b` responses
- **Live Phase 6 Queries Executed:** `['Q_BROKER_QUEUE', 'Q_CONSUMER_LAT', 'Q_TELEMETRY_HEALTH']`
- **Gates:** Phase 5 `AMBIGUOUS_DIAGNOSIS` → Phase 7 `INCONCLUSIVE_VERIFICATION` → Phase 8 `UNSUPPORTED_DIAGNOSIS` → Coordinator **`ABSTAIN`**
- **Phase 9 Package:** **`PKG_6920F3B2A1`** → **`BLOCKED_INELIGIBLE`**, **`execution_status=NOT_EXECUTED`**, `passport_hash=da3393d06e157ae0071a6c9c4fb98904caa2f1ba1b02a47fa7944fbfbecd0beb`
- **Fault Recovery:** **`COMPLETED`**

### Scenario B — Clearly Labelled `EVALUATION_FIXTURE` (Source: `EXP_EVL_1134_31134`, `PAIR::consumer_slowdown+schema_corruption`)
- **Approve Flow (`EXP_R2B_89447C` / `WF_F7AF1580EE` / `PKG_5E18D5C12B`):**
  - Dynamic Replay Queries: `['Q_BROKER_QUEUE', 'Q_BROKER_DLQ', 'Q_VALIDATOR_ERR', 'Q_CONSUMER_LAT', 'Q_TELEMETRY_HEALTH']`
  - Gates: Phase 5 `ACCEPTED_KNOWN_DIAGNOSIS` → Phase 7 `VERIFIED_DIAGNOSIS` → Phase 8 `REHEARSAL_APPROVED` → Coordinator **`ACCEPT`**
  - Tournament: `RECOMMENDATION_SELECTED`, 3 non-dominated Pareto-optimal options: `['INT_MULTI_COMPONENT_FIX@1.0', 'INT_RESTORE_CONSUMER_INTERVAL@0.5', 'INT_MULTI_COMPONENT_FIX@0.5']`
  - Rollback Readiness: **`ROLLBACK_VERIFIED_IN_SIMULATION`**
  - Assurance Passport: `23a0566a5c15623dfd7a23a21790a08756ced6afd21caf31c179ee24f4ea25eb` (`valid_integrity=True`, `approval_binding_valid=True`, `requires_fresh_review=False`)
  - Human Decisions: `REQUEST_MODIFICATIONS` → `MODIFICATIONS_REQUESTED` → `APPROVE` → `APPROVED_NOT_EXECUTED` (**`NOT_EXECUTED`**)
- **Reject Flow (`EXP_R2R_977D9A` / `PKG_3B2D0B73C8`):** `REJECTED` (**`NOT_EXECUTED`**)
- **Pending UI Demo Package (`EXP_UI_C408BA` / `WF_C1398101BD` / `PKG_DF14623419`):** Left in **`PENDING_HUMAN_APPROVAL`**

---

## 3. UI & Proxy Validation Status (Task 1)

All **6 UI-backed routes** were verified live through the Vite proxy (`http://127.0.0.1:5173/api/*`):
- `GET http://127.0.0.1:5173/` → **`200`**
- `POST /api/remediation/tournament/run` → **`200`** (`RECOMMENDATION_SELECTED`, frontier `['INT_INCREASE_BROKER_DRAIN@1.0', 'INT_INCREASE_BROKER_DRAIN@0.5']`)
- `POST /api/remediation/rollback/simulate` → **`200`** (`ROLLBACK_VERIFIED_IN_SIMULATION`)
- `GET /api/remediation/packages/PKG_5E18D5C12B/verify-passport` → **`200`** (`valid=True`, `binding=True`)
- `GET /api/telemetry/snapshot?refresh=true` → **`200`** (5 live services)
- `GET /api/remediation/packages?limit=5` → **`200`** (`count=5`)
- `GET /api/investigation/query-catalogue` → **`200`** (`count=8`)

**Honest Browser Screenshot Note:** Automated browser subagent screenshot capture was explicitly canceled by the user mid-run and was NOT restarted out of respect for user control. All backend proxy endpoints and the Vite production build passed; manual interactive browser click-through / screenshot capture can be done directly at `http://127.0.0.1:5173/` during pitch rehearsal.

---

## 4. Final Regression, Build, Shutdown & Artifact Integrity

- **Full Single-Run Pytest (`tests/phase1`–`tests/phase9`):** **`87 passed, 0 failed, 1 warning in 122.76s (0:02:02)`** (warning: pre-existing `StarletteDeprecationWarning`).
- **Frontend Production Build (`npm run build`):** **PASS** (`1591 modules transformed`, `0` errors, **`2.60s`**).
- **Orphan Port Check (`5173`, `8001`–`8007`, `8014`–`8020`):** **`ALL_TRACEWISE_PORTS_CLEAR_NO_ORPHANS`**.
- **SQLite `PRAGMA integrity_check` (`11/11` DBs in `data/`):** **`ok`** on all (`evidence_registry.db`, `fault_injector/ground_truth.db`, `local_runtime/{agent_workflows,approval_packages,broker,ground_truth,operational,telemetry}.db`, `platform/{broker,operational,telemetry}.db`).
- **Model Artifact SHA-256:** **`2309a28c185c182a176edc01f24385c87a1af340680db8f9fd8b15d5edb46915`**.
