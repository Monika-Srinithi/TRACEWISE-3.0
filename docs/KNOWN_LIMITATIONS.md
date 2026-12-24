# TRACEWISE 3.0 – Known Limitations

## Environment & Infrastructure Limitations

1. **Docker Unavailable on Development Host:**
   - `docker` and Docker Desktop are not installed on the current Windows host.
   - **Mitigation:** We provide a complete `platform/docker-compose.yml` for standard Docker environments (PostgreSQL, Redis, Prometheus, Loki, Tempo, Grafana, microservices) AND a native **Local Multi-Process Runner** (`scripts/run_local_platform.py`) that spawns real, independent FastAPI/Uvicorn OS processes on separate localhost ports with SQLite/PostgreSQL-compatible SQLAlchemy and a live HTTP/in-memory stream broker.
   - **Honesty Clause:** Local multi-process runs validate real inter-service HTTP/stream communication, real latency, real fault injection, and real telemetry, but containerized Docker Compose execution (Prometheus/Loki/Tempo/Grafana containers) cannot be executed on this host without Docker installed.

2. **Empty Initial Workspace:**
   - No pre-existing TRACEWISE 3.0 prototype or research dataset was present in `d:\Projects\TRACEWISE 3.0` at Phase 0.
   - **Mitigation:** All modules and benchmark baselines (A–F) are implemented from scratch following the exact mathematical specifications in the project brief (600 twin runs/hypothesis, 5 single + 10 pair hypotheses, original thresholds, 200 evaluation runs/cell, jitter 0.7–1.3, 5% missing signal, lognormal noise 0.05–0.30).

3. **Local LLM Capacity:**
   - Available local Ollama models are `qwen2.5:3b` and `llama3.2:3b` on a 16 GB RAM host.
   - **Mitigation:** All critical mathematical inference, verification, and security gates are deterministic Python; LLM calls are scoped to structured explanation and reporting with strict schema validation and deterministic fallback.

4. **Adaptive Investigation & Conformal Coverage Scope (Phase 6 Audit):**
   - Phase 5's finite-sample conformal guarantee applies strictly to **passive full-coverage** observations (`conformal_guarantee_preserved=True`). When Phase 6 adaptively acquires queries (`queries_executed > 0`), `conformal_guarantee_preserved=False` because adaptive stopping and partial-to-full feature growth are not covered by the passive calibration cohort.
   - Single-step EIG uses 15-bin marginal Gaussian discretization (which can differ slightly in rank from 51-bin discretization on wide latency tails).

5. **Evidence Commitments & Necessity Scope (Phase 7):**
   - SHA-256 hash chains are anchored in a local SQLite registry (`evidence_registry.db`) rather than an external KMS/ledger, so they are tamper-evident against partial edits but not against an adversary with full root write access.
   - Canonicalization rounds floats to 8 decimal places (`round(f, 8)`), so sub-`5e-9` float differences intentionally collide.
   - Leave-one-out necessity measures diagnostic sensitivity under the Phase 4 Bayesian model, not physical causal proof.

6. **Counterfactual Simulation Scope (Phase 8):**
   - `CounterfactualTwinRuntime` simulates interventions by interpolating and sampling in the learned Phase 3 `TwinFingerprintModel` multivariate Gaussian space using Common Random Numbers, rather than executing live distributed code paths.
   - `INT_AGGRESSIVE_BROKER_FLUSH` models downstream latency spikes parametrically (`downstream_latency_spike_ms`).
   - `REHEARSAL_APPROVED` means simulated twin criteria only and **never** authorizes automatic live production remediation.


