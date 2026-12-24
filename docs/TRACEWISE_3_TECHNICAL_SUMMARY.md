# TRACEWISE 3.0 — Technical Summary

**System:** TRACEWISE 3.0 (Calibrated Differential Reenactment for Root-Cause Diagnosis)  
**Implemented Scope:** Phases 0–8 (`logistics_platform/`, `fault_injector/`, `tracewise/twin/`, `tracewise/diagnosis/`, `tracewise/abstention/`, `tracewise/investigation/`, `tracewise/evidence_verification/`, `tracewise/counterfactual/`)  
**Verification:** `62 passed, 0 failed, 1 warning` (`pytest tests/phase1`–`tests/phase8 -v`, 121.94s)

## Pipeline Architecture

1. **Live Platform (`logistics_platform/`)**: 6 FastAPI services (Producer, Broker, Consumer, Schema Validator, Operational Processor, Telemetry) with SQLite stream persistence and `traceparent` correlation.
2. **Fault Injection (`fault_injector/`)**: Deterministic controller for 5 single + 10 pair faults with isolated `ground_truth.db` and crash/restart recovery.
3. **Twin Fingerprints (`tracewise/twin/`)**: 10-feature (`twin-feat-v1.0`) shrinkage-covariance Gaussian models (`twin-fp-v2-calibrated`) trained on 160 runs, calibrated on 80, evaluated on 160 (`0.7937` nearest-match rate).
4. **Bayesian Diagnosis (`tracewise/diagnosis/`)**: Covariance-aware log-space posterior over 16 hypotheses (`0.7937` Top-1, `0.9313` Top-3, `1.0192` log loss, `0.0969` ECE).
5. **Conformal Abstention (`tracewise/abstention/`)**: Class-conditional Mahalanobis conformal gate calibrated on 320 independent runs (`alpha=0.05`: `1.0` accepted accuracy, `0.0875` singleton acceptance, `0.9812` marginal coverage, `0.0` unknown false acceptance vs. `1.0` in Phase 4).
6. **EIG Investigation (`tracewise/investigation/`)**: 15-bin Gaussian CDF EIG planner with 8 read-only connectors (`1.8125` mean queries vs. `3.85` random; `0.3027` vs. `0.1425` nats/query).
7. **Evidence Gate (`tracewise/evidence_verification/`)**: `canon-v1.0` canonicalization, SHA-256 hash-chain manifests (`1.0` tampering/duplicate/provenance detection on 60 mutated records), and leave-one-out necessity testing.
8. **Counterfactual Rehearsal (`tracewise/counterfactual/`)**: Isolated CRN twin simulation (`cf-sim-v1.0`) gated by Phase 7 manifest verification (`31/31` controlled cases passed; **APPROVED WITH LIMITATIONS**).

## Key Limitations

- Phase 8 is a steady-state Gaussian feature-vector simulator (not discrete-event queueing), and CRN inflates paired Cohen's $d$.
- Phase 6 adaptive investigation sets `conformal_guarantee_preserved=False`.
- Phase 7 hash chains use local SQLite (`evidence_registry.db`) rather than an external KMS/ledger.
- Phases 9–10 (adversarial security suite, Baselines A–F benchmark, React/TS dashboard) and live Docker Compose execution remain future work.
