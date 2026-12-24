# TRACEWISE 3.0 – Ground-Truth Security & Isolation

1. **Physical Database Separation:** Ground-truth records (`experiments`, `injection_records`, `audit_log`) are stored exclusively in `data/fault_injector/ground_truth.db`, completely separate from `data/platform/operational.db`, `broker.db`, and `telemetry.db`.
2. **Token-Protected Control Plane:** Both `fault_injector/app.py` (`/experiments*`, `/audit-log`) and the minimal service hooks (`/_control/fault`) require `X-Fault-Controller-Token` (HTTP `403` on missing/invalid token).
3. **Zero Label Exposure:** Operational telemetry endpoints (`/snapshot`, `/metrics`, `/logs`, `/traces`) never receive or expose `experiment_id`, `fault_id`, `fault_type`, or ground-truth labels.
4. **No Arbitrary SQL / Shell Execution:** All parameters are strictly typed and bounded via Pydantic `FaultSpec` models; no shell commands or dynamic SQL are constructed from request inputs.
5. **Audit Trail:** Every `CREATE_EXPERIMENT`, `START_EXPERIMENT`, `STOP_EXPERIMENT`, `CANCEL_EXPERIMENT`, and conflict rejection is logged with timestamp, actor, outcome, and details in `audit_log`.
