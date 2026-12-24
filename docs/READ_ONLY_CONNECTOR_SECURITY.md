# TRACEWISE 3.0 – Read-Only Connector Security

1. **HTTP GET Only:** `LiveReadOnlyConnector` executes only `httpx.get(...)` against `/metrics`, `/streams/.../metrics`, and `/services/health`.
2. **Read-Only SQLite:** `Q_PROCESSOR_DB_RO` opens `operational.db` with URI `?mode=ro` (`uri=True`) and `PRAGMA query_only = ON`, and rejects any SQL not starting with `SELECT `.
3. **Zero Ground-Truth or Fault-Control Access:** `tracewise/investigation/` contains zero imports or references to `ground_truth.db`, `fault_injector`, or `/_control/fault`.
4. **Verified by Tests:** `test_connector_read_only_enforcement_and_live_platform` verifies non-SELECT SQL rejection and live read-only queries against running Phase 1 services.
