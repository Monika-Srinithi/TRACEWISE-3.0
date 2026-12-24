# PHASE 5 IMPLEMENTATION REPORT – Calibrated Conformal-Style Abstention & Unknown-Fault Gate

**Completion Date:** 2026-12-21  
**Status:** COMPLETE & VERIFIED  

---

## 1. Summary of Implementation

Implemented `tracewise/abstention/` (12 modular files) integrating class-conditional split-conformal p-values with Phase 4 Bayesian posteriors:
- Independent 320-run live conformal calibration cohort (`20` runs/class × `16` classes, seeds `41000–41319`).
- Genuine 20-run out-of-model unknown-fault cohort across 4 unseen scenarios (`seeds 51000–51019`).
- Dual-gate decision policy (`ACCEPTED_KNOWN_DIAGNOSIS`, `NORMAL_OPERATION`, `AMBIGUOUS_DIAGNOSIS`, `UNKNOWN_OR_OUT_OF_MODEL`, `INSUFFICIENT_EVIDENCE`) with SHA-256 model integrity verification and read-only FastAPI endpoints (`/diagnose/verified`).

## 2. Key Results

- Eliminated unknown-fault false acceptance from **`1.0000`** (Phase 4 closed-world Bayes) down to **`0.0000`** (`0/20` at $\alpha = 0.05$ and $\alpha = 0.10$), with `1.0000` total unknown abstention (`0.7500` strict `UNKNOWN_OR_OUT_OF_MODEL`).
- Achieved `0.9812` empirical marginal coverage at $\alpha = 0.05$ (`1.0000` accepted accuracy, `0.0000` selective risk).

## 3. Known Limitations

1. **Conservative Acceptance Rate on Passive 3-Sample Windows:** Because overlapping pair faults produce `mean_prediction_set_size = 5.7375` at $\alpha = 0.05$, requiring singleton conformal sets yields `0.0875` acceptance (`0.1812` at $\alpha = 0.10$). Phase 6 active investigation will gather targeted evidence to shrink prediction sets.
2. **Pilot Calibration Sample Size (`n = 20` per class):** Supports $\alpha = 0.05$ and $\alpha = 0.10$, but not $\alpha = 0.01$ in class-conditional mode without $n_H \ge 99$.
