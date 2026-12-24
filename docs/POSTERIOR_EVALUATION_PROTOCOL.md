# TRACEWISE 3.0 – Posterior Evaluation Protocol

1. **Untouched Held-Out Dataset:** `data/twin/datasets_expanded/evaluation.json` ($N = 160$ live experiments, 10 per hypothesis across all 16 classes).
2. **No Leakage:** Neither `twin_fingerprint_model_v2.json` nor any prior/likelihood parameter is tuned on evaluation labels.
3. **Metrics Evaluated:**
   - Top-1 accuracy (with 95% Wilson confidence interval) and Top-3 accuracy.
   - Proper scoring rules: Multiclass Log Loss and Brier Score.
   - Calibration: Expected Calibration Error (ECE) across 10 confidence bins.
   - Discrimination: Normal specificity, fault sensitivity, single-vs-pair mode accuracy, per-hypothesis precision/recall/F1, confusion matrix.
   - Ablations: Phase 3 Nearest-Fingerprint vs Marginal-Independent Bayes vs Covariance-Gaussian (Uniform) vs Covariance-Gaussian (Operational) vs 10%/25% missing-signal robustness.
4. **Reproducibility Command:** `python -m scripts.run_phase4_evaluation`
