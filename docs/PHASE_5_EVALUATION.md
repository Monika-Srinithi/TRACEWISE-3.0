# TRACEWISE 3.0 – Phase 5 Evaluation Results

**Report Artifact:** `artifacts/abstention/phase5_evaluation_report.json`

## 1. Known-Class & Unknown-Fault Summary

| Method / Setting | Known Acceptance | Accepted Acc | Selective Risk | Empirical Coverage (95% CI) | Mean Set Size | Unknown False-Accept | Unknown Strict Detect |
|---|---|---|---|---|---|---|---|
| Phase 4 Closed-World Bayes | `1.0000` | `0.7937` | `0.2063` | — | — | **`1.0000`** (20/20) | `0.0000` |
| **Phase 5 (`mahalanobis_norm`, $\alpha=0.05$)** | `0.0875` | **`1.0000`** | **`0.0000`** | **`0.9812`** (`[0.9463, 0.9936]`) | `5.7375` | **`0.0000`** (0/20) | **`0.7500`** |
| Phase 5 (`mahalanobis_norm`, $\alpha=0.10$) | `0.1812` | `0.9655` | `0.0345` | `0.9563` (`[0.9125, 0.9786]`) | `3.5375` | **`0.0000`** (0/20) | **`0.7500`** |
| Phase 5 (`neg_log_likelihood_per_dim`, $\alpha=0.05$) | `0.0875` | `1.0000` | `0.0000` | `0.9812` (`[0.9463, 0.9936]`) | `5.7375` | **`0.0000`** (0/20) | **`0.7500`** |

## 2. Unknown-Fault Breakdown ($\alpha = 0.05$, $N = 20$)

- `UNKNOWN::extreme_processor_regime`: **5/5** `UNKNOWN_OR_OUT_OF_MODEL`
- `UNKNOWN::oscillating_latency`: **5/5** `UNKNOWN_OR_OUT_OF_MODEL`
- `UNKNOWN::validator_unavailable`: **5/5** `UNKNOWN_OR_OUT_OF_MODEL`
- `UNKNOWN::triple_fault`: **5/5** `AMBIGUOUS_DIAGNOSIS` (safely abstained; overlaps multiple pair hypotheses)

## 3. Stress Cohorts ($\alpha = 0.05$)

- **Noisy Telemetry (`lognormal(0, 0.25)`):** `empirical_coverage = 0.9187`, `accepted_accuracy = 0.9231`, `selective_risk = 0.0769`, `known_to_unknown = 0.0063`.
- **Missing Telemetry (20% drop):** `empirical_coverage = 0.9500`, `accepted_accuracy = 1.0000`, `selective_risk = 0.0000`, `known_to_unknown = 0.0125`.
- **Insufficient Evidence ($N = 10$):** `1.0000` (`10/10` `INSUFFICIENT_EVIDENCE`).
- **Mean Decision Latency:** `10.333 ms` per diagnosis.
