# TRACEWISE 3.0 – Fault Catalogue

## Single Faults (5)

| Fault Type | Target Service | Parameters & Bounds | Mechanism | Expected Signal Impact | Recovery |
|---|---|---|---|---|---|
| `producer_slowdown` | `producer` | `interval_multiplier` `[1.5, 20.0]`, `delay_ms` `[0.0, 2000.0]` | Scales generator loop interval | `producer.throughput_rps` DOWN, `consumer.throughput_rps` DOWN | Reset multiplier=1.0, delay=0.0 |
| `broker_backlog` | `broker` | `visibility_delay_sec` `[0.5, 10.0]` | Delays `PENDING` message visibility in `consume()` | `broker.queue_backlog` UP, `consumer.throughput_rps` DOWN | Reset `visibility_delay_sec=0.0`; backlog drains |
| `consumer_slowdown` | `consumer` | `delay_ms` `[50.0, 3000.0]` | Bounded async delay per message in `process_one_batch()` | `consumer.latency_avg_ms` UP, `broker.queue_backlog` UP | Reset `delay_ms=0.0` |
| `schema_corruption` | `producer` | `corruption_rate` `[0.1, 1.0]` | Seeded deterministic corruption of `status` & `weight_kg` | `schema_validator.error_rate` UP, `broker.dead_letter_count` UP | Reset `corruption_rate=0.0` |
| `processor_slowdown` | `processor` | `delay_ms` `[50.0, 3000.0]` | Bounded sync delay before DB commit in `/process` | `processor.latency_avg_ms` UP, `processor.latency_p95_ms` UP | Reset `delay_ms=0.0` |

## Pair Faults

Any combination of **two distinct** single faults from the catalogue above (10 unique pairs). Parameters targeting the same service (e.g., `producer_slowdown` + `schema_corruption`) are merged cleanly on start and cleared together on stop.
