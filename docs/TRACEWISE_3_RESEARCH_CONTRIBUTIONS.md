# TRACEWISE 3.0 — Research Contributions

## Positioning

TRACEWISE 3.0 does not claim multi-agent RCA, Bayesian inference, conformal prediction, or digital twins as individual inventions. Its contribution is their **calibrated, evidence-verified integration** for data-platform root-cause diagnosis and safe intervention rehearsal.

## Defensible Contributions (Grounded in Observed Artifacts)

1. **Empirical Twin Fingerprinting on a Live Multi-Service Platform (Phases 1–3)**
   - Built a 6-service FastAPI platform with deterministic fault injection (5 single + 10 pair faults) and strict train/calibration/evaluation split isolation (`400` expanded live runs + `320` conformal calibration runs + `20` unknown-fault runs).
   - Demonstrated `0.8933` single-vs-pair mode separability and `0.7937` nearest-fingerprint match rate across 16 hypotheses.

2. **Covariance-Aware Bayesian Diagnosis Over Single & Pair Faults (Phase 4)**
   - Joint multivariate Gaussian likelihoods outperform marginal independent Bayes on log loss (`1.0192` vs. `1.0761`), Brier score (`0.266` vs. `0.2763`), and ECE (`0.0969` vs. `0.1119`), while exposing closed-world overconfidence (`1.0` false acceptance on unseen faults).

3. **Class-Conditional Conformal Abstention & Unknown-Fault Gate (Phase 5)**
   - Reduces unknown-fault false acceptance from `1.0` (Phase 4) to `0.0` (`0/20`, 95% Wilson CI `[0.0, 0.1611]`) and achieves `1.0` accepted accuracy (`14/14` singletons) at $\alpha = 0.05$, while transparently reporting low singleton acceptance (`0.0875`) caused by overlapping fault fingerprints.

4. **Expected Information Gain (EIG) Adaptive Read-Only Investigation (Phase 6)**
   - Cuts mean queries by more than half (`1.8125` vs. `3.85` random / `3.8375` fixed-priority) and more than doubles entropy reduction per query (`0.3027` vs. `0.1425` nats/query), with `0` duplicate/overlapping observations and explicit `conformal_guarantee_preserved=False` tracking.

5. **Cryptographic Evidence Commitments & Leave-One-Out Necessity Gate (Phase 7)**
   - Separates hash integrity (`1.0` tampering detection across 60 mutated records) from diagnostic necessity (`NECESSARY`, `CONTRIBUTING`, `REDUNDANT`, `IRRELEVANT`, `CONTRADICTORY`), preventing valid hashes alone from certifying unsupported diagnoses (`8/140` `VERIFIED_DIAGNOSIS`, `130/140` `INCONCLUSIVE_VERIFICATION`).

6. **Evidence-Gated Counterfactual Fix Rehearsal with Normal-Envelope Safety Bounds (Phase 8)**
   - Integrates Phase 7 manifest verification with matched-seed CRN twin rehearsal (`31/31` controlled cases), demonstrating that anchoring safety bounds to `max(baseline_mean, normal_mean)` avoids false safety rejections during normal load restoration while blocking harmful side effects (`INT_AGGRESSIVE_BROKER_FLUSH`).
