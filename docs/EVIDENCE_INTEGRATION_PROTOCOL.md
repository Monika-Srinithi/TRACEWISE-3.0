# TRACEWISE 3.0 – Evidence Integration & Anti-Double-Counting Protocol

1. **Provenance Fields:** Every `EvidenceObservation` carries `evidence_id` (`EVD_...`), `query_id`, `source_id`, `observation_timestamp`, `window_start`, `window_end`, `metric_name`, `target_feature_name`, `overlap_group`, `is_duplicate`, `is_overlapping`, and `statistically_integrated`.
2. **Duplicate & Overlap Guard:**
   - Identical `(query_id, window_start, window_end)` -> `is_duplicate = True`, excluded from statistical update.
   - Same `overlap_group` already observed (e.g., `Q_PROCESSOR_DB_RO` and `Q_PROCESSOR_LAT` both in `"processor_lat"`) or feature already populated -> `is_overlapping = True`, preserved as explanatory context with `statistically_integrated = False`.
3. **Re-evaluation:** After integrating a genuinely new observation into `FeatureVector`, both Phase 4 `BayesianDiagnosisEngine` and Phase 5 `VerifiedDiagnosisGate` re-run on the updated vector.
