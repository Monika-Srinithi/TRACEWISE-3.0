# TRACEWISE 3.0 — Live Pipeline Defect Investigation & Integration Audit

**Audit Date:** 2026-12-22  
**Reference Experiments:** `EXP_E981263AB4` (pre-fix baseline), `EXP_54B8D9CEF7` (post-fix live verification, `broker_backlog`, seed `9105`)  
**Strict Constraints:** No trained models, calibration cohorts, evaluation datasets, thresholds, or verification gates were modified.

---

## 1. Executive Summary of Findings

| Category | Finding | Resolution / Status |
|---|---|---|
| **1. Confirmed Frontend Defects** | (a) `InvestigationRunRequest` sent `samples/policy/max_queries` instead of `initial_feature_vector/selection_policy/max_steps` (HTTP 422); (b) `OverviewView.tsx` read non-existent `investigation.entropy_reduction` (UI crash); (c) `EvidenceVerificationRequest` sent `diagnosed_response` instead of `diagnosis_response` (HTTP 422); (d) Evidence IDs used `ev_<id>_01` instead of `^EVD_[A-Z0-9_]{4,32}$`; (e) `VerificationReport` UI read `integrity_valid` instead of `integrity_validation.valid` | **FIXED in `frontend/`** (`client.ts`, `types/tracewise.ts`, `App.tsx`, `OverviewView.tsx`, `EvidenceView.tsx`); `npm run build` passes (`0` errors, `28.93s`). |
| **2. Backend Integration Behaviour** | Phase 6 `/investigation/run` returns `0` adaptive queries when `initial_feature_vector` already has 100% coverage (`_initial_overlap_groups` marks all 8 overlap groups as observed). | **Working as designed** (overlap protection); frontend now also executes `POST /api/investigation/execute` (`Q_BROKER_QUEUE` -> `7`) to demonstrate live read-only querying. |
| **3. Genuine Model & Environmental Limitations** | Under `broker_backlog` (`EXP_E981263AB4` and `EXP_54B8D9CEF7`), Phase 4 returned `consumer_slowdown` (`100.0%`). Two causes observed: (i) in `TwinFingerprintModel`, `broker_pending_count__mean` has `normal_scale = 0.1667`, so backlog `7–11` yields `z = +41..+65`, where `consumer_slowdown`'s larger covariance along that axis incurs a smaller Gaussian quadratic penalty (`-86.15` vs `-124.50` for `broker_backlog`); (ii) during `EXP_54B8D9CEF7`, host CPU contention also elevated live `Consumer p99` to `898 ms` (`Processor p99 = 331 ms`), giving `consumer_slowdown` the minimum Mahalanobis distance (`d = 2.08`). | **Model preserved unmodified**; honestly documented as a genuine Phase 4 closed-world tail-variance & host-load limitation. |
| **4. Correct Abstention & Safety Rejections** | Phase 5 rejected Phase 4's `100.0%` `consumer_slowdown` posterior (`AMBIGUOUS_DIAGNOSIS` in `EXP_E981263AB4`, `UNKNOWN_OR_OUT_OF_MODEL: [∅]` in `EXP_54B8D9CEF7` due to `Consumer p99 = 898ms` + `Processor p99 = 331ms` + `backlog = 7`). Phase 7 verified SHA-256 integrity (`integrity_validation.valid = true`) and flagged `EVIDENCE_PROVENANCE_FAILURE` on synthetic UI metadata. Phase 8 rejected rehearsal as `UNSUPPORTED_DIAGNOSIS` because Phase 5 abstained. | **Working as designed**; zero unsafe interventions permitted. |
| **5. Remaining Unverified Behaviour** | Singleton `ACCEPTED_KNOWN_DIAGNOSIS` → `VERIFIED_DIAGNOSIS` → `REHEARSAL_APPROVED` on a live Phase 2 fault under concurrent browser load was not achieved (transient live runs triggered Phase 5 abstention); verified separately via held-out evaluation fixture `EXP_EVL_1134_31134` in `TRACEWISE_3_FINAL_DEMO_VALIDITY_AUDIT.md`. | Explicitly distinguished in UI and docs. |

---

## 2. Detailed Task Investigation

### Task 1 — Bayesian Diagnostic Investigation (`EXP_E981263AB4` & `EXP_54B8D9CEF7`)
- Verified `BayesianDiagnosisEngine.diagnose_samples()` directly on a 3-sample `TelemetrySample` with `broker_pending_count = 10`, `consumer_latency_p99_ms = 77.3`, `processor_latency_p99_ms = 26.5`:
  - `consumer_slowdown`: `log_likelihood = -86.15`, `posterior = 1.0`
  - `broker_backlog`: `log_likelihood = -124.50`, `posterior = 0.0`
- Root cause: **Not a frontend mapping bug.** In `twin_fingerprint_model_v2.json`, `broker_pending_count__mean` has `normal_median = 0.1667`, `normal_scale = 0.1667`, and `broker_backlog` training mean `z = 3.8`. At live `backlog = 10–11` (`z ~ 60`), `consumer_slowdown` has higher learned variance along `broker_pending_count__mean`, yielding a higher Gaussian log-likelihood in the far tail. Additionally, during `EXP_54B8D9CEF7`, live `Consumer p99` reached `898 ms`, matching `consumer_slowdown` (`d = 2.08`).

### Task 2 — Phase 7 Evidence ID & Schema Alignment
- Backend regex (`tracewise/evidence_verification/evidence_id_validator.py`): `^EVD_[A-Z0-9_]{4,32}$`.
- Frontend updated to emit `EVD_${cleanId}_01` (e.g., `EVD_EXP_54B8D9CEF7_01`), send `diagnosis_response`, and read `integrity_validation.valid` and `necessity_analysis.items`.

### Task 3 — Phase 6 Zero-Query Investigation
- `InvestigationController._initial_overlap_groups(fv)` marks every `overlap_group` whose `target_feature_name` is non-null in `initial_feature_vector` as already observed.
- Because the 10-feature live vector had 100% coverage, all 8 query overlap groups were already covered, so `run_investigation` legitimately returned `0` queries (`No feasible queries remaining within budget/overlap constraints.`).
- Live read-only querying was independently demonstrated via `POST /api/investigation/execute` (`{"query_id": "Q_BROKER_QUEUE"}`), returning `7` during `EXP_54B8D9CEF7`.

### Task 4 & Task 5 — Phase 3 Live Evaluation & Same-Experiment Continuity
- `OverviewView.tsx` Card 4 and Phase 3 workflow row now display the minimum Mahalanobis distance computed by Phase 3/5 on the live feature vector (`min Mahalanobis=consumer_slowdown (d=2.08)` in `EXP_54B8D9CEF7`), rather than relying on `coverage=100%`.
- Unified ID `EXP_54B8D9CEF7` flowed continuously through Phases 1–8; Phase 7 received live `Q_BROKER_QUEUE` observation (`7`) with `EVD_EXP_54B8D9CEF7_01` and `source_id: "broker-01"` constructed by the frontend orchestrator.

---

## 3. Regression & Live Verification Results

- **Frontend Build (`cd frontend; npm run build`):** `tsc -b && vite build` passed (`0` errors, `28.93s`).
- **Backend Regression (`pytest tests/phase6 tests/phase7 tests/phase8 -v`):** **32 passed, 0 failed, 1 warning** in **87.41s**.
- **Live Browser Verification (`EXP_54B8D9CEF7`, `broker_backlog`, seed `9105`):**
  - All 8 workflow rows populated with unified ID `EXP_54B8D9CEF7`, `0` HTTP 4xx/5xx errors, `0` console errors.
  - `Stop & Recover` cleanly stopped `EXP_54B8D9CEF7` (`status: COMPLETED`).
  - No trained models, calibration data, or evaluation datasets were modified.
