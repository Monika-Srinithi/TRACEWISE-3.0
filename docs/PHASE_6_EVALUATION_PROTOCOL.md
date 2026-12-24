# TRACEWISE 3.0 – Phase 6 Evaluation Protocol

- **Cohorts:** Identical partial-telemetry initial observations (`coverage = 0.30`: `producer_gen_rate`, `broker_pending_count__mean`, `validator_error_rate__mean`) derived from untouched `data/twin/datasets_expanded/evaluation.json` ($N = 160$) and `data/abstention/unknown_fault_cohort.json` ($N = 20$).
- **Policies Compared:** `passive` (0 queries), `random`, `fixed_priority`, `ig_only`, `cost_aware_ig`.
- **Reproducibility Command:** `python -m scripts.run_phase6_evaluation` -> `artifacts/investigation/phase6_evaluation_report.json`.
