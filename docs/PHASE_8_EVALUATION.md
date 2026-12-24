# Phase 8 — Counterfactual Fix Rehearsal Evaluation

## 1. Summary Results

Executed via `python -m scripts.run_phase8_evaluation`, outputting `artifacts/counterfactual/phase8_evaluation_report.json` (`simulation_version="cf-sim-v1.0"`):

- **Total Cases**: 31
- **Passed Cases**: 31
- **Pass Rate**: **100.0% (1.0)**

| Category | Total | Passed | Expected Outcome |
|---|---:|---:|---|
| `single_fault_correct` | 5 | 5 | `REHEARSAL_APPROVED` |
| `pair_fault_multi_fix` | 10 | 10 | `REHEARSAL_APPROVED` |
| `negative_control_noop` | 5 | 5 | `REHEARSAL_REJECTED` |
| `wrong_target_intervention` | 5 | 5 | `REHEARSAL_REJECTED` |
| `unsafe_side_effect` | 2 | 2 | `UNSAFE_INTERVENTION` |
| `unsupported_diagnosis` | 2 | 2 | `UNSUPPORTED_DIAGNOSIS` |
| `invalid_proposal` | 1 | 1 | `INVALID_INTERVENTION` |
| `tampered_manifest` | 1 | 1 | `INVALID_INTERVENTION` |

## 2. Key Empirical Observation

During initial evaluation, restoring `producer_slowdown` to `NORMAL` increased `consumer_latency_p99_ms__max` by `+429.02 ms` relative to the starved fault baseline because normal throughput restores normal consumer load. Anchoring hard safety bounds to `max(baseline_mean, normal_mean)` (and `min(baseline_mean, normal_mean)` for throughput) cleanly distinguishes **returning to normal operating load** from **genuine unsafe regressions** such as `INT_AGGRESSIVE_BROKER_FLUSH` (`+160 ms` beyond normal).
