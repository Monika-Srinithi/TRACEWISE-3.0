# TRACEWISE 3.0 – Evidence Necessity Methodology

1. **Leave-One-Out Removal:** For each `EvidenceRecord`, removes `target_feature_name` from an immutable copy of `FeatureVector` and re-runs Phase 4 `BayesianDiagnosisEngine`.
2. **Metrics Computed:** `top_hypothesis_changed`, `decision_changed`, `top_prob_delta`, Total Variation Distance (`TVD`), KL divergence (smoothed with `1e-12`), and `entropy_delta`.
3. **Classifications:**
   - `INCONCLUSIVE`: Multiple integrated records share the same `overlap_group` (correlated evidence cannot be isolated independently) or baseline evidence is insufficient.
   - `REDUNDANT`: Not `statistically_integrated` (duplicate/overlap context) or `1e-5 <= TVD < 0.01`.
   - `CONTRADICTORY`: Removing evidence increases $P(H^*)$ by $\ge 0.02$.
   - `NECESSARY`: `top_hypothesis_changed` OR `decision_changed` OR `top_prob_delta >= 0.05` OR `TVD >= 0.05`.
   - `CONTRIBUTING`: `0.01 <= TVD < 0.05`.
   - `IRRELEVANT`: `TVD < 1e-5`.
4. **Distinction:** Measures model-based diagnostic sensitivity, **not** physical causal proof.
