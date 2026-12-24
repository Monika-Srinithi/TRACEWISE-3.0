# PHASE 5 FINAL RESEARCH VERIFICATION AUDIT

**Audit Date:** 2026-12-21  
**Recommendation:** **APPROVED FOR PHASE 6**  

---

## 1. Conformal Statistical Correctness (Task 1)

Inspected `nonconformity.py`, `calibration.py`, `conformal_engine.py`, `prediction_set.py`, and `abstention_gate.py`:
1. **Class-Conditional Calibration:** `build_calibration_artifact` scores each calibration run against its own true `hypothesis_id` (`s_map[rec.hypothesis_id]`) and stores sorted per-class arrays.
2. **Finite-Sample p-Value:** `compute_conformal_p_value` implements $p(H, x) = (1 + |\{i : s_i \ge s(H, x)\}|) / (n_H + 1)$ with $+1$ correction.
3. **Conservative Tie Handling:** Default `tie_mode="conservative"` uses `>=`, ensuring exact finite-sample validity under ties.
4. **Score Direction:** Larger `mahalanobis_norm` ($D_M / \sqrt{d_{\text{obs}}}$) and larger `neg_log_likelihood_per_dim` ($-\ell / d_{\text{obs}}$) both mean poorer conformity; smaller p-values correspond to larger nonconformity.
5. **Missing-Feature Comparability:** Dividing by $\sqrt{d_{\text{obs}}}$ (or $d_{\text{obs}}$) keeps partial-coverage observations on a comparable per-dimension scale without fabricating missing features.
6. **Frozen Preprocessing & Hash Enforcement:** Both calibration and evaluation use `FeatureExtractor(feature_version=model.feature_version)` with `model.normal_medians`. `VerifiedDiagnosisGate` enforces `model_version`, `feature_version`, and `SHA-256` hash (`2309a28c185c182a176edc01f24385c87a1af340680db8f9fd8b15d5edb46915`) match.
7. **Prediction-Set Convention:** `build_prediction_set` includes hypotheses with `p_value > alpha`, yielding nominal marginal/class-conditional coverage $\ge 1 - \alpha$ under within-class exchangeability.

---

## 2. Investigation of Low Known Acceptance at $\alpha = 0.05$ (Task 2)

On `data/twin/datasets_expanded/evaluation.json` ($N = 160$):
- **Accepted Known Diagnoses:** **14 / 160 (`8.75%`)** (`PAIR::processor_slowdown+schema_corruption`: 8/10, `PAIR::consumer_slowdown+processor_slowdown`: 5/10, `PAIR::consumer_slowdown+schema_corruption`: 1/10).
- **Singleton Sets:** 14 | **Multiple-Hypothesis Sets:** 146 | **Empty Sets:** 0 | **Insufficient Evidence:** 0 | **Ambiguous Diagnoses:** 146 | **Known-to-Unknown False Rejections:** 0.
- **Coverage by Class:** `1.00` (10/10) for 15 of 16 classes; `0.70` (7/10) for `PAIR::processor_slowdown+producer_slowdown` (marginal coverage `157/160 = 0.9812`).
- **Root Cause:** Low acceptance is driven by **overlapping fault fingerprints in 3-sample passive windows** combined with the **strict singleton-only acceptance policy** and conservative $\alpha = 0.05$ ($n_H = 20 \implies p_{\min} = 1/21 = 0.0476$, so any score $\le s_{(19)}$ stays in the set). It is **not** caused by missing telemetry or insufficient coverage. This directly motivates Phase 6 active investigation.

---

## 3. Unknown-Fault Scenario Analysis (Task 3)

Evaluated on `data/abstention/unknown_fault_cohort.json` ($N = 20$, $\alpha = 0.05$ and $\alpha = 0.10$):

| Scenario | $n$ | `UNKNOWN_OR_OUT_OF_MODEL` | `AMBIGUOUS_DIAGNOSIS` | `INSUFFICIENT_EVIDENCE` | False Accepted Known |
|---|---|---|---|---|---|
| `UNKNOWN::triple_fault` | 5 | 0 | 5 | 0 | 0 |
| `UNKNOWN::validator_unavailable` | 5 | 5 | 0 | 0 | 0 |
| `UNKNOWN::extreme_processor_regime` | 5 | 5 | 0 | 0 | 0 |
| `UNKNOWN::oscillating_latency` | 5 | 5 | 0 | 0 | 0 |
| **Total** | **20** | **15 (`0.75`)** | **5 (`0.25`)** | **0** | **0 (`0.00`)** |

- **Definitions:** *Strict unknown detection rate* = fraction receiving `UNKNOWN_OR_OUT_OF_MODEL` (`15/20 = 0.75`). *Unknown false-acceptance rate* = fraction receiving `ACCEPTED_KNOWN_DIAGNOSIS` or `NORMAL_OPERATION` (`0/20 = 0.00`, vs `20/20 = 1.00` in Phase 4 closed-world Bayes).
- **Why 25% were `AMBIGUOUS_DIAGNOSIS`:** `UNKNOWN::triple_fault` combines three known fault mechanisms (`broker_backlog + consumer_slowdown + processor_slowdown`), so its 3-sample symptoms overlap multiple known pair hypotheses and remain in a `MULTIPLE` conformal set—still safely abstained (`0/5` false acceptances).

---

## 4. Confidence Intervals & Statistical Claims (Task 4)

All intervals are 95% Wilson score confidence intervals:

| Metric | $\alpha = 0.05$ Estimate (95% CI) | $\alpha = 0.10$ Estimate (95% CI) |
|---|---|---|
| Known Acceptance Rate ($N=160$) | `0.0875` (`[0.0528, 0.1415]`) | `0.1812` (`[0.1293, 0.2482]`) |
| Accepted Accuracy | `1.0000` (`14/14`, `[0.7847, 1.0000]`) | `0.9655` (`28/29`, `[0.8282, 0.9939]`) |
| Empirical Marginal Coverage ($N=160$) | `0.9812` (`[0.9463, 0.9936]`) | `0.9563` (`[0.9125, 0.9786]`) |
| Unknown Strict Detection ($N=20$) | `0.7500` (`[0.5313, 0.8881]`) | `0.7500` (`[0.5313, 0.8881]`) |
| Unknown False Acceptance ($N=20$) | `0.0000` (`[0.0000, 0.1611]`) | `0.0000` (`[0.0000, 0.1611]`) |

Observing `0/20` unknown false acceptances yields a 95% upper bound of `16.11%` (rule-of-three $\approx 3/20 = 15\%$) and does **not** prove a zero real-world false-acceptance rate. Conformal coverage applies to known exchangeable classes and does **not** guarantee out-of-model unknown-fault detection.

---

## 5. Coverage–Risk Trade-off (Task 5)

| Policy / $\alpha$ | Known Acceptance | Accepted Acc | Selective Risk | Mean Set Size | Unknown False-Accept |
|---|---|---|---|---|---|
| Phase 4 Bayes (no abstention) | `1.0000` | `0.7937` | `0.2063` | — | `1.0000` |
| Phase 5 Gate ($\alpha = 0.05$) | `0.0875` | `1.0000` | `0.0000` | `5.7375` | `0.0000` |
| Phase 5 Gate ($\alpha = 0.10$) | `0.1812` | `0.9655` | `0.0345` | `3.5375` | `0.0000` |

Raising $\alpha$ from `0.05` to `0.10` more than doubles known acceptance (`8.75% -> 18.12%`) while introducing a `3.45%` selective risk (`1` error in `29` accepted).

---

## 6. Provenance & Leakage Audit (Task 6)

Verified `0` experiment-ID overlap and `0` seed overlap across all 5 datasets:
- `data/twin/datasets_expanded/train.json` (160)
- `data/twin/datasets_expanded/calibration.json` (80)
- `data/twin/datasets_expanded/evaluation.json` (160)
- `data/abstention/conformal_calibration_cohort.json` (320; 20/class; seeds `41000–41319`)
- `data/abstention/unknown_fault_cohort.json` (20; seeds `51000–51019`)
- Calibration manifest: `artifacts/abstention/conformal_calibration.json` (`SHA_MATCH: True`).

---

## 7. Full Regression Verification (Task 7)

No source code changed after the verified full regression run:
- **Command:** `pytest tests/phase1 tests/phase2 tests/phase3 tests/phase4 tests/phase5 -v`
- **Result:** **30 passed, 0 failed, 1 warning in 271.21s (0:04:31)**

---

## 8. Final Recommendation

**APPROVED FOR PHASE 6**
