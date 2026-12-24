# TRACEWISE 3.0 – Unknown-Fault Experiment Design

To evaluate out-of-model detection without relying solely on synthetic noise or missingness, we collected **20 genuine out-of-model live runs** (`data/abstention/unknown_fault_cohort.json`, seeds `51000–51019`, 5 runs per scenario):

1. **`UNKNOWN::triple_fault`:** Simultaneous `broker_backlog` (`2.5s`) + `consumer_slowdown` (`250ms`) + `processor_slowdown` (`250ms`) — three simultaneous faults outside the 5-single + 10-pair space.
2. **`UNKNOWN::validator_unavailable`:** `schema_validator` process terminated during the observation window (`unhealthy_service_count = 1.0`, unseen in training).
3. **`UNKNOWN::extreme_processor_regime`:** `processor` `delay_ms` in `[1100, 1400]ms` + `schema_corruption` (`0.9`), far outside the `[180, 420]ms` training parameter regime.
4. **`UNKNOWN::oscillating_latency`:** Non-stationary alternating `processor` delay (`50ms` / `900ms`) within the window.

All unknown-fault ground truth was stored separately (`data/abstention/gt_unknown.db`) and never exposed to `tracewise/abstention/`.
