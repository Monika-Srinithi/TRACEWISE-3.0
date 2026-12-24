# PHASE 6 INDEPENDENT RESEARCH & IMPLEMENTATION AUDIT

**Audit Date:** 2026-12-21  
**Scope:** `tracewise/investigation/`, `tracewise/abstention/` integration, security, and evaluation integrity.  
**Explicit Phase 7 Readiness Decision:** **APPROVED FOR PHASE 7**  

---

## 1. Executive Verdict

Phase 6 (`Information-Gain Investigation Planner & Read-Only Connectors`) is mathematically sound, strictly read-only, isolated from ground truth, and passes **38 / 38** tests across Phases 1–6. One material statistical-validity nuance was identified and explicitly bounded during the audit: **adaptively acquired observations do not automatically inherit Phase 5's passive full-coverage conformal guarantee**, so `InvestigationResult.conformal_guarantee_preserved` is now explicitly set to `False` whenever `queries_executed > 0`.

---

## 2. Mathematical Correctness Findings (`information_gain.py`)

1. **Entropy & EIG:** `estimate_expected_information_gain` genuinely computes $IG(Q) = H(H \mid E) - \sum_k P(o_k \mid E, Q)\,H(H \mid E, o_k)$ in nats.
2. **Learned Distributions:** `_discretized_likelihoods` uses `model.fingerprints[h].mean[feature]` and `max(fp.std[feature], 0.25 * normal_scale, 1e-3)` integrated over Gaussian CDF bins normalized to $\sum_k P(o_k \mid H, Q) = 1.0$.
3. **Unvalidated Approximation:** Single-step EIG uses **marginal** 1D Gaussian likelihoods per query rather than full 10D conditional simulation; full covariance-aware updates run after each observation via Phase 4.
4. **No Double-Counting:** `evidence_integrator.py` only populates previously `None` feature slots and excludes duplicate/overlapping observations (`overlap_group`).

---

## 3. Cost-Aware Ranking Findings (Why `cost_aware_ig == ig_only`)

Across all `160 / 160` known evaluation cases, `ig_only` and `cost_aware_ig` selected **identical query sequences**. Auditing the ranked outputs (`Q_CONSUMER_LAT`: `eff_cost=1.45, EIG=0.5470`; `Q_PROCESSOR_LAT`: `eff_cost=1.45, EIG=0.4781`; `Q_PROCESSOR_DB_RO`: `eff_cost=2.5875, EIG=0.4781`; `Q_BROKER_DLQ`: `eff_cost=1.2375, EIG=0.0078`) confirms this is a **legitimate result**: the two primary latency queries share identical `effective_cost = 1.45`, while `Q_PROCESSOR_DB_RO` has identical EIG to `Q_PROCESSOR_LAT` at higher cost (so `ig_only`'s cost tie-breaker also ranks `Q_PROCESSOR_LAT` first). Added `test_cost_aware_ranking_differs_from_ig_only` proving divergence when costs differ (`5.0` vs `0.5`) at comparable EIG.

---

## 4. IG Prediction-vs-Observed Validation & Discretization

- **15-bin vs 51-bin EIG (on dev `calibration.json`, never eval):** `RANK_15 == RANK_51` is `False` (`Q_PRODUCER_RATE` vs `Q_PROCESSOR_LAT` swap rank 2/3 under uniform prior because 15 uniform bins slightly coarse-grain wide latency tails).
- **Prediction Error:** `cost_aware_ig` achieved `Spearman = 0.7538`, `MAE = 0.1253` nats across 290 steps; only `7 / 290` (`2.4%`) steps overpredicted EIG by `> 0.5` nats.

---

## 5. Conformal Validity Assessment (Critical Research Review)

- **Finding:** `InvestigationController` feeds adaptively grown `FeatureVector`s (`coverage` growing `0.30 -> 0.50+`) into `VerifiedDiagnosisGate.diagnose_feature_vector(fv)`, which uses `conformal_calibration.json` calibrated on **passive full-coverage (`1.0`)** runs.
- **Implication:** Adaptive selection + data-dependent stopping violates exchangeability with passive full-coverage calibration; therefore, finite-sample conformal guarantees do **not** automatically transfer to `queries_executed > 0` outcomes.
- **Mitigation Applied:** Added `conformal_guarantee_preserved: bool` on `InvestigationResult` (`True` iff `queries_executed == 0`, `False` when adaptive queries were executed) and verified via `test_failed_query_missing_obs_and_conformal_guarantee_flag`.
- **Proposed Adaptive Calibration Protocol (Future):** Collect a separate adaptive-policy calibration cohort using identical initial partial-telemetry masks + the frozen planner/stopping rule, then calibrate class-conditional nonconformity scores on the resulting terminal `FeatureVector`s.

---

## 6. Early-Stop Analysis (`EIG < 0.002`)

- **Stop Reasons (`cost_aware_ig`, $N=160$):** `150` stopped by `min_eig_threshold`, `10` stopped by `ACCEPTED_KNOWN_DIAGNOSIS`, `0` hit `max_steps` or budget.
- **Trade-off:** Early stopping cut queries by **53%** (`1.81` vs `3.84` fixed) and cost by **56%** (`2.50` vs `5.72`), while `fixed_priority` (continuing to `3.84` queries) resolved 4 additional cases (`0.0875` vs `0.0625` acceptance). The threshold was set as an engineering stopping rule, not tuned on evaluation labels.

---

## 7. Unknown-Fault Analysis ($N = 20$)

| Scenario ($n=5$ each) | `passive` | `random` / `fixed` / `ig_only` / `cost_aware_ig` |
|---|---|---|
| `UNKNOWN::extreme_processor_regime` | `5/5` `UNKNOWN_OR_OUT_OF_MODEL` | `5/5` `UNKNOWN_OR_OUT_OF_MODEL` |
| `UNKNOWN::oscillating_latency` | `5/5` `UNKNOWN_OR_OUT_OF_MODEL` | `5/5` `UNKNOWN_OR_OUT_OF_MODEL` |
| `UNKNOWN::triple_fault` | `5/5` `AMBIGUOUS_DIAGNOSIS` | `5/5` `AMBIGUOUS_DIAGNOSIS` |
| `UNKNOWN::validator_unavailable` | `5/5` `INSUFFICIENT_EVIDENCE` | `5/5` `UNKNOWN_OR_OUT_OF_MODEL` |

**False Acceptance:** `0 / 20` (`0.0000`) across all 5 policies. Passive had `0.50` strict detection because missing `validator_error_rate` dropped initial coverage to `0.20 < 0.30`; active queries raised coverage and restored `0.75` strict detection.

---

## 8. Security & Evaluation Integrity

- **Read-Only Security:** `LiveReadOnlyConnector` uses HTTP `GET` only and SQLite `?mode=ro` + `PRAGMA query_only = ON` (`SELECT`-only). Zero `ground_truth` or `fault_injector` references in `tracewise/investigation/`. (Application-level enforcement; not OS-level sandboxing.)
- **Evaluation Integrity:** All 5 policies ran on identical initial partial `FeatureVector`s, seeded deterministically, with zero use of evaluation labels in planning.

---

## 9. Tests & Reproducibility

- **Command:** `pytest tests/phase1 tests/phase2 tests/phase3 tests/phase4 tests/phase5 tests/phase6 -v`
- **Result:** **38 passed, 0 failed, 1 warning in 145.73s (0:02:25)** (includes 3 new audit tests in `tests/phase6/test_audit_gaps.py`).

---

## 10. Confirmed Defects & Corrective Actions

1. **Medium (Mitigated):** Adaptive `FeatureVector`s previously lacked an explicit flag distinguishing them from passive conformal-guaranteed results -> **Fixed** via `conformal_guarantee_preserved: bool` on `InvestigationResult`.
2. **Low (Documented):** 15-bin vs 51-bin EIG discretization can reorder similarly informative queries (`RANK_15 != RANK_51`), and `EIG < 0.002` stops before resolving some conformal ambiguities.

**Explicit Phase 7 Readiness Decision:** **APPROVED FOR PHASE 7**
