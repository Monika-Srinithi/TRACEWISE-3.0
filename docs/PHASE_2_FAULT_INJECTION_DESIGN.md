# TRACEWISE 3.0 – Phase 2 Fault Injection Design

## 1. Architecture & Isolation

The Fault Injection subsystem (`fault_injector/`) operates independently of the 6 operational microservices (`logistics_platform/`) and maintains its own dedicated SQLite WAL database (`data/fault_injector/ground_truth.db`).

- **Zero Ground-Truth Leakage:** Operational services receive only raw runtime parameters (`delay_ms`, `interval_multiplier`, `visibility_delay_sec`, `corruption_rate`, `seed`) via `POST /_control/fault` authenticated with `X-Fault-Controller-Token`. They never receive or store `experiment_id`, `fault_id`, `fault_type`, or ground-truth labels.
- **Experiment Lifecycle State Machine:**
  `CREATED -> VALIDATED -> RUNNING -> STOPPING -> COMPLETED`
  with error/recovery states `FAILED`, `CANCELLED`, and `RECOVERY_REQUIRED`.
- **Safety & Conflict Prevention:**
  - Concurrent `RUNNING` experiments cannot target the same microservice (`TargetConflictError` -> HTTP `409`).
  - Partial start failures trigger automatic rollback of already-applied targets and record `FAILED` (or `RECOVERY_REQUIRED` if rollback fails).
  - `stop_experiment` is idempotent and `recover_interrupted()` clears any interrupted `RUNNING` or `RECOVERY_REQUIRED` experiments.

## 2. API Endpoints (`fault_injector/app.py`)

- `GET /health` — Controller health and catalogue size.
- `GET /fault-catalogue` — Supported fault definitions, bounds, and expected impacts.
- `POST /experiments` — Create and validate single- or pair-fault experiment (token-protected).
- `POST /experiments/{experiment_id}/start` — Inject fault(s) into target service(s) (token-protected).
- `POST /experiments/{experiment_id}/stop` — Idempotently clear fault(s) and record recovery (token-protected).
- `POST /experiments/recover` — Recover all interrupted experiments (token-protected).
- `GET /experiments` & `GET /experiments/{experiment_id}` — Query ground-truth experiment records (token-protected).
- `GET /audit-log` — Query immutable controller audit log (token-protected).
