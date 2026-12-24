# PHASE 6 IMPLEMENTATION REPORT – Information-Gain Investigation Planner & Read-Only Connectors

**Completion Date:** 2026-12-21  
**Status:** COMPLETE & VERIFIED  

---

## 1. Summary of Implementation

Implemented `tracewise/investigation/` (16 modular files) providing:
- 8 approved read-only queries mapped to real Phase 1 endpoints and read-only SQLite (`PRAGMA query_only = ON`).
- Exact Shannon-entropy Expected Information Gain `IG(Q)` over Phase 3 learned Gaussian marginals + cost-adjusted utility `IG(Q) / EffectiveCost(Q)`.
- Duplicate and `overlap_group` anti-double-counting protection (`EVD_XXXX` provenance).
- Full active investigation loop integrated with Phase 4 Bayes and Phase 5 Conformal Gate, plus read-only FastAPI endpoints (`/investigation/plan`, `/execute`, `/run`, `/query-catalogue`, `/status`, `/model-info`, `/health`).

## 2. Key Results

- `cost_aware_ig` reduced mean queries by **53%** (`1.81` vs `3.85` random / `3.84` fixed) and cost by **56–60%** (`2.50` vs `5.72–6.32`) while achieving the same `0.5486` nats entropy reduction (`0.3027` nats/query, Spearman `0.7538`), `100%` accepted accuracy, and `0%` unknown false acceptance.
- Phase 6 unit, live read-only, API, and isolation tests (`pytest tests/phase6 -v`): **5 passed in 13.49s**.

## 3. Known Limitations

1. **Early-Stop on Bayesian EIG vs Conformal Ambiguity:** Stopping when Bayesian `EIG < 0.002` saves 53% of queries, but occasionally stops while the conformal prediction set still has `>1` hypothesis (`0.0625` vs `0.0875` acceptance).
2. **Marginal EIG Approximation:** Single-step EIG uses discretized marginal Gaussian distributions from Phase 3 rather than full 10D conditional simulation; full joint evaluation runs after each observation via Phase 4+5.
