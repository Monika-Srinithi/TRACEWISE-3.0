# TRACEWISE 3.0 – Phase 3 Held-Out Evaluation

**Evaluation Dataset:** `data/twin/datasets/evaluation.json` (32 held-out live experiments, 2 per hypothesis)  
**Model Artifact:** `artifacts/twin/twin_fingerprint_model.json`  

## 1. Aggregate Results

- **Normal vs. Fault Separation:**
  - `mean_normal_fit_on_normal`: **0.2233**
  - `mean_normal_fit_on_fault`: **0.0013**
- **Single vs. Pair Mode Separability:** **0.8667**
- **Overall Nearest-Fingerprint Match Rate (16 classes):** **0.6562** (21 / 32)
- **Missing Telemetry Sensitivity:**
  - 10% signal drop: `mean_coverage = 1.0`, `match_rate = 0.7188`
  - 25% signal drop: `mean_coverage = 0.9859`, `match_rate = 0.5938`

## 2. Per-Hypothesis Held-Out Results

| Hypothesis | Eval Count | Mean Fit Score | Mean Mahalanobis | Nearest Match Rate |
|---|---|---|---|---|
| `NORMAL` | 2 | 0.2233 | 41.3543 | 0.50 |
| `broker_backlog` | 2 | 0.7542 | 2.2643 | 1.00 |
| `consumer_slowdown` | 2 | 0.5503 | 3.4832 | 1.00 |
| `processor_slowdown` | 2 | 0.5226 | 3.6030 | 1.00 |
| `producer_slowdown` | 2 | 0.7299 | 2.5017 | 1.00 |
| `schema_corruption` | 2 | 0.3664 | 34.5952 | 0.50 |
| `PAIR::broker_backlog+consumer_slowdown` | 2 | 0.4449 | 14.9199 | 0.00 |
| `PAIR::broker_backlog+processor_slowdown` | 2 | 0.8238 | 1.9061 | 0.50 |
| `PAIR::broker_backlog+producer_slowdown` | 2 | 0.7925 | 2.1508 | 1.00 |
| `PAIR::broker_backlog+schema_corruption` | 2 | 0.6502 | 2.9295 | 0.50 |
| `PAIR::consumer_slowdown+processor_slowdown` | 2 | 0.0937 | 8.1440 | 0.50 |
| `PAIR::consumer_slowdown+producer_slowdown` | 2 | 0.4794 | 4.2107 | 0.50 |
| `PAIR::consumer_slowdown+schema_corruption` | 2 | 0.7844 | 2.1987 | 1.00 |
| `PAIR::processor_slowdown+producer_slowdown` | 2 | 0.0043 | 10.5721 | 0.00 |
| `PAIR::processor_slowdown+schema_corruption` | 2 | 0.5028 | 3.7900 | 1.00 |
| `PAIR::producer_slowdown+schema_corruption` | 2 | 0.8253 | 1.9544 | 0.50 |

## 3. Pair-Fault Non-Additivity Analysis

Measured relative deviation `||delta_pair - (delta_f1 + delta_f2)|| / ||delta_f1 + delta_f2||` in standardized space:
- `PAIR::broker_backlog+producer_slowdown`: **1.4776** (high non-additivity: slower producer reduces queue growth under backlog)
- `PAIR::producer_slowdown+schema_corruption`: **0.9943** (slower producer reduces invalid event rate)
- `PAIR::broker_backlog+schema_corruption`: **0.9730** (delayed visibility delays downstream schema validation errors)
- `PAIR::consumer_slowdown+processor_slowdown`: **0.0799** (nearly additive latency)

This confirms that pair-fault fingerprints cannot be accurately synthesized by linearly adding single-fault effects.
