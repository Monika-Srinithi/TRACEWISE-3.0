# TRACEWISE 3.0 – Phase 5 Evaluation Protocol

- **Known Evaluation Cohort:** Untouched `data/twin/datasets_expanded/evaluation.json` ($N = 160$).
- **Unknown Evaluation Cohort:** Independent `data/abstention/unknown_fault_cohort.json` ($N = 20$).
- **Stress Cohorts:** Lognormal multiplicative noise ($\sigma = 0.25$, $N = 160$), 20% randomly missing signals ($N = 160$), and 10 zero-coverage insufficient-evidence cases.
- **Baselines & Ablations:** Phase 4 Closed-World Bayes vs Phase 5 Bayes+Conformal (`mahalanobis_norm` at $\alpha \in \{0.05, 0.10\}$ and `neg_log_likelihood_per_dim` at $\alpha = 0.05$).
- **Reproducibility Command:** `python -m scripts.run_phase5_pipeline --stage evaluate`
