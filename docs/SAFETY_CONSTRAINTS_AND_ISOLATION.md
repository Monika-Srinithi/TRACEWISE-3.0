# Safety Constraints and Isolation

## 1. Operational Isolation Boundary

`tracewise/counterfactual/` is strictly isolated from the live logistics platform and fault-injection infrastructure:
- **Zero live service calls**: Does not import `httpx` or `requests`, and never communicates with live Phase 1 microservice ports.
- **Zero fault injector access**: Does not import `fault_injector` or access `ground_truth.db`.
- **Zero persistent state mutation**: Does not write to `operational.db`, `broker.db`, `telemetry.db`, or `evidence_registry.db`.
- **Verified by AST test**: `tests/phase8/test_counterfactual_rehearsal.py::test_isolation_no_live_platform_or_fault_injector_imports` parses every module in `tracewise/counterfactual/` and asserts none of the forbidden modules are imported.

## 2. Hard Safety Constraints (`safety_evaluator.py`)

An intervention is classified `UNSAFE_IN_SIMULATION` (resulting in `UNSAFE_INTERVENTION`) if any metric degrades beyond the allowed margin relative to **both** the pre-intervention baseline and the `NORMAL` operating envelope:
- **Latency regression**: `consumer_latency_p99_ms__max` or `processor_latency_p99_ms__max` exceeds `max(baseline, normal) + 50.0 ms`.
- **Error rate increase**: `validator_error_rate__mean`, `validator_invalid_rate`, or `broker_dead_letter_rate` exceeds `max(baseline, normal) + 0.03`.
- **Backlog regression**: `broker_pending_count__mean` exceeds `max(baseline, normal) + 3.0`.
- **Throughput drop**: `producer_gen_rate` drops below `min(baseline, normal) - 0.50 rps`.
- **Unhealthy services**: `unhealthy_service_count__mean` exceeds `max(baseline, normal) + 0.25`.

## 3. Scope Limitation

Passing all simulated safety checks (`SAFE_IN_SIMULATION` / `REHEARSAL_APPROVED`) is **never** proof of real-world production safety. Every `RehearsalReport` embeds an explicit `simulation_disclaimer`.
