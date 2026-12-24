# TRACEWISE 3.0 – Phase 7 Evaluation Protocol

- **Known Cohort:** 140 investigations generated from untouched `data/twin/datasets_expanded/evaluation.json` via Phase 6 `cost_aware_ig` (cases with $\ge 1$ queried evidence record).
- **Synthetic Mutation Suite:** 20 cases × 3 mutation types = 60 mutated cases (tampered value, duplicate ID, invalid provenance), kept strictly distinct from real operational observations.
- **Unknown-Fault Cohort:** 20 out-of-model runs from `data/abstention/unknown_fault_cohort.json`.
- **Reproducibility Command:** `python -m scripts.run_phase7_evaluation` -> `artifacts/evidence_verification/phase7_evaluation_report.json`.
