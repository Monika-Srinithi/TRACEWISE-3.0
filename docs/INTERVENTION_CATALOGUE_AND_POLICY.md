# Intervention Catalogue and Policy

## 1. Supported Interventions (`INTERVENTION_CATALOGUE`)

| Intervention ID | Target Component | Default Parameters | Bounds | Purpose |
|---|---|---|---|---|
| `INT_RESTORE_PRODUCER_RATE` | `producer` | `restore_fraction=1.0` | `[0.1, 1.0]` | Restore producer emission rate |
| `INT_INCREASE_BROKER_DRAIN` | `broker` | `restore_fraction=1.0` | `[0.1, 1.0]` | Restore broker drain / visibility |
| `INT_RESTORE_CONSUMER_INTERVAL` | `consumer` | `restore_fraction=1.0` | `[0.1, 1.0]` | Restore consumer processing rate |
| `INT_RESTORE_SCHEMA_CONFIG` | `schema_validator` | `restore_fraction=1.0` | `[0.1, 1.0]` | Restore approved event schema |
| `INT_RESTORE_PROCESSOR_CAPACITY` | `processor` | `restore_fraction=1.0` | `[0.1, 1.0]` | Restore processor capacity |
| `INT_MULTI_COMPONENT_FIX` | `multi_service` | `restore_fraction=1.0` | `[0.1, 1.0]` | Coordinated fix for pair faults |
| `INT_NEGATIVE_CONTROL_NOOP` | `none` | `restore_fraction=0.0` | `[0.0, 0.0]` | Negative control (zero change) |
| `INT_AGGRESSIVE_BROKER_FLUSH` | `broker` | `restore_fraction=1.0`, `downstream_latency_spike_ms=140.0` | `[0.5, 1.0]`, `[60.0, 400.0]` | Intentional side-effect test case |

## 2. Eligibility & Decision Policy

1. **Evidence Gate**: If `manifest` is missing (when `require_verified_manifest=True`) or `verify_integrity()` fails -> `INVALID_INTERVENTION`.
2. **Diagnosis Eligibility**: `UNKNOWN_OR_OUT_OF_MODEL`, `AMBIGUOUS_DIAGNOSIS`, `INSUFFICIENT_EVIDENCE`, `NORMAL_OPERATION`, or non-`VERIFIED_DIAGNOSIS` gate status -> `UNSUPPORTED_DIAGNOSIS`.
3. **Parameter & Target Validation**: Unknown ID or out-of-bounds parameters -> `INVALID_INTERVENTION`.
4. **Safety Gate**: Hard safety constraint violation -> `UNSAFE_INTERVENTION`; insufficient repetitions (`< 3`) -> `REHEARSAL_INCONCLUSIVE`.
5. **Efficacy Check**: Requires at least one fault-primary metric to improve with 95% CI excluding 0 and `|cohens_d| >= 0.25`; otherwise `REHEARSAL_REJECTED`.
6. **Simulation Disclaimer**: `REHEARSAL_APPROVED` reflects simulated twin criteria only and **does NOT authorize automatic live production remediation**.
