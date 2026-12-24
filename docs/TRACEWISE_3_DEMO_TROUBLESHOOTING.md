# TRACEWISE 3.0 — Demo Troubleshooting Guide

## 1. Common Issues & Resolutions

### `ModuleNotFoundError: No module named 'tracewise'`
- **Cause:** Running a standalone script outside the repo root without `PYTHONPATH` set.
- **Fix (PowerShell):**
  ```powershell
  $env:PYTHONPATH="."
  ```

### HTTP 422 Validation Error on `/diagnose` or `/diagnose/verified`
- **Cause:** Sending raw `features` dict instead of `samples` (list of `TelemetrySample`) or omitting required `FeatureVector` fields (`sample_count`, `values`, `coverage`).
- **Fix:** Pass `{"samples": rec["samples"]}` directly from a telemetry capture or dataset record, or include `sample_count`, `values`, and `coverage` when passing `feature_vector`.

### Port Already in Use During `run_local_platform.py`
- **Cause:** Default ports `8001`–`8006` are occupied by a previous run.
- **Fix:** Pass `--port-offset 100` (if supported by your runner call) or terminate lingering Python/Uvicorn processes before restarting.

### `INT_RESTORE_CONSUMER_INTERVAL` Rejected on Pair Faults
- **Cause:** Applying a single-component fix to a diagnosed `PAIR::...` fault leaves the second fault active, which can fail safety or efficacy checks.
- **Fix:** Select `INT_MULTI_COMPONENT_FIX` for diagnosed `PAIR::` hypotheses.

### `DuplicateCommitmentError` in Phase 7 `/evidence/commit`
- **Cause:** Re-submitting the same `investigation_id` to a persistent `evidence_registry.db`.
- **Fix:** Use a fresh `investigation_id` per demo run or point `registry_db_path` to a clean temporary directory.

### Docker Compose Commands Fail
- **Cause:** Docker Desktop / `docker` CLI is not installed on the current Windows host.
- **Fix:** Use the native multi-process runner (`python -m scripts.run_local_platform`) and FastAPI services directly.
