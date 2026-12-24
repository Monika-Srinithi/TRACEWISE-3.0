# TRACEWISE 3.0 — Verified Demonstration Scenarios

All four scenarios below were **executed and verified** on 2026-12-21 using the actual FastAPI services (`TestClient`) and frozen artifacts (`artifacts/twin_v2/twin_fingerprint_model_v2.json`, `artifacts/abstention/conformal_calibration.json`).

---

## Scenario 1: Known-Fault End-to-End Diagnosis, Verification & Rehearsal Approval

- **Input Sample:** Held-out evaluation experiment `EXP_EVL_1134_31134` (`data/twin/datasets_expanded/evaluation.json`), true label `PAIR::consumer_slowdown+schema_corruption`.
- **API Sequence & Observed Responses:**
  1. `POST /diagnose` (Phase 4):
     - `posteriors[0].hypothesis_id`: `"PAIR::consumer_slowdown+schema_corruption"`
     - `posteriors[0].posterior_probability`: `1.0`
  2. `POST /diagnose/verified` (Phase 5):
     - `decision_status`: `"ACCEPTED_KNOWN_DIAGNOSIS"`
     - `accepted_hypothesis`: `"PAIR::consumer_slowdown+schema_corruption"`
     - `prediction_set`: `["PAIR::consumer_slowdown+schema_corruption"]` (singleton)
  3. `POST /evidence/commit` (Phase 7):
     - Commits `EvidenceRecord` (`ev_demo_001`) into an isolated SQLite registry and returns `EvidenceManifest` with SHA-256 `manifest_hash`.
  4. `POST /counterfactual/plan` (Phase 8):
     - Returns `["INT_RESTORE_CONSUMER_INTERVAL", "INT_RESTORE_SCHEMA_CONFIG", "INT_MULTI_COMPONENT_FIX"]`.
  5. `POST /counterfactual/rehearse` (`INT_MULTI_COMPONENT_FIX`, `seed=8801`, `n_repetitions=10`):
     - `decision`: `"REHEARSAL_APPROVED"`
     - `safety_assessment.verdict`: `"SAFE_IN_SIMULATION"`

---

## Scenario 2: Unknown / Out-of-Model Fault Abstention

- **Input Sample:** Unseen fault experiment `EXP_UNK_0010_51010` (`data/abstention/unknown_fault_cohort.json`), scenario `UNKNOWN::extreme_processor_regime`.
- **API Sequence & Observed Responses:**
  1. `POST /diagnose/verified` (Phase 5):
     - `decision_status`: `"UNKNOWN_OR_OUT_OF_MODEL"`
     - `prediction_set`: `[]` (empty conformal set)
  2. `POST /counterfactual/rehearse` (Phase 8):
     - `decision`: `"UNSUPPORTED_DIAGNOSIS"` (simulation is blocked for out-of-model diagnoses).

---

## Scenario 3: Evidence-Integrity Failure (Tampered Manifest)

- **Input:** Valid `EvidenceRecord` paired with a tampered `EvidenceManifest` (`manifest_hash = "0" * 64`).
- **API Sequence & Observed Responses:**
  1. `POST /evidence/verify-commitment` (Phase 7):
     - `valid`: `false`
  2. `POST /counterfactual/rehearse` (Phase 8):
     - `decision`: `"INVALID_INTERVENTION"`
     - `manifest_verified`: `false` (Phase 7 integrity gate blocks counterfactual simulation).

---

## Scenario 4: Counterfactual Safety Rejection (Unsafe Side Effect)

- **Input:** Diagnosed `broker_backlog` (`ACCEPTED_KNOWN_DIAGNOSIS`, `VERIFIED_DIAGNOSIS`) with `INT_AGGRESSIVE_BROKER_FLUSH` (`restore_fraction=1.0`, `downstream_latency_spike_ms=160.0`, `seed=8804`, `n_repetitions=10`).
- **API Sequence & Observed Response:**
  - `POST /counterfactual/rehearse` (Phase 8):
    - `decision`: `"UNSAFE_INTERVENTION"`
    - `safety_assessment.verdict`: `"UNSAFE_IN_SIMULATION"`
    - `hard_violations`: `["processor_latency_p99_ms__max exceeded safe envelope by +78.24ms (limit +50.00ms)"]`
- **Contrast:** Running `INT_INCREASE_BROKER_DRAIN` on `broker_backlog` (verified in `phase8_evaluation_report.json` and `tests/phase8`) yields `"REHEARSAL_APPROVED"` (`"SAFE_IN_SIMULATION"`).
