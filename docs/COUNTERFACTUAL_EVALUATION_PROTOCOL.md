# Counterfactual Evaluation Protocol

## 1. Controlled Evaluation Design (`tracewise/counterfactual/evaluation.py`)

Because live production remediation is out of scope and unsafe to automate blindly, Phase 8 is evaluated using a **31-case controlled offline protocol** (`scripts/run_phase8_evaluation.py`):

1. **Single-Fault Correct Interventions (5 cases)**: All 5 Phase 2 single faults paired with their matching catalogue intervention -> expected `REHEARSAL_APPROVED`.
2. **Pair-Fault Multi-Component Fixes (10 cases)**: All 10 Phase 2 pair faults paired with `INT_MULTI_COMPONENT_FIX` -> expected `REHEARSAL_APPROVED`.
3. **Negative Control No-Op (5 cases)**: `INT_NEGATIVE_CONTROL_NOOP` (`restore_fraction=0.0`) across all 5 single faults -> expected `REHEARSAL_REJECTED`.
4. **Wrong-Target Interventions (5 cases)**: Deliberately mismatched single-fault interventions (`allow_wrong_target_for_eval=True`) -> expected `REHEARSAL_REJECTED`.
5. **Unsafe Side-Effect Interventions (2 cases)**: `INT_AGGRESSIVE_BROKER_FLUSH` with `downstream_latency_spike_ms=160.0` -> expected `UNSAFE_INTERVENTION`.
6. **Unsupported Diagnoses (2 cases)**: `UNKNOWN::triple_fault` (`UNKNOWN_OR_OUT_OF_MODEL`) and `AMBIGUOUS_DIAGNOSIS` -> expected `UNSUPPORTED_DIAGNOSIS`.
7. **Invalid Parameters (1 case)**: Out-of-bounds `restore_fraction=2.5` -> expected `INVALID_INTERVENTION`.
8. **Tampered Phase 7 Manifest (1 case)**: Corrupted `manifest_hash` -> expected `INVALID_INTERVENTION` with `manifest_verified=False`.
