# TRACEWISE 3.0 – Evidence-ID & Provenance Protocol

1. **Evidence-ID Format:** `^EVD_[A-Z0-9_]{4,32}$`, unique per investigation, bound to `investigation_id`, and associated with an approved `query_id` in `QUERY_CATALOGUE`.
2. **Provenance Consistency:** Verifies `source_service`, `metric_name`, `target_feature_name`, `overlap_group`, `data_version`, and approved connector `source_id` prefix (`http://`, `https://`, `replay://{svc}/`, `sqlite_ro://{svc}`).
3. **Important Distinction:** Provenance verification establishes traceability and metadata consistency with approved connectors—it does **not** prove that the underlying sensor/service measurement is physically truthful.
