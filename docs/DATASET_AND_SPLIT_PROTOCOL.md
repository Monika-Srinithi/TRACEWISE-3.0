# TRACEWISE 3.0 – Dataset and Split Protocol

## 1. Strict Three-Way Separation

| Split | Purpose | Experiment ID Prefix | Seed Range | Runs / Hypothesis | Total Experiments |
|---|---|---|---|---|---|
| `train` | Learn normal & fault fingerprints | `EXP_TRN_` | `10000–19999` | 3 | 48 |
| `calibration` | Reserved for Phase 5 conformal calibration | `EXP_CAL_` | `20000–29999` | 2 | 32 |
| `evaluation` | Held-out evaluation only | `EXP_EVL_` | `30000–39999` | 2 | 32 |

Total live experiments collected: **112** (`NORMAL` + 5 single faults + 10 pair faults).

## 2. Leakage Prevention

`validate_split_isolation` enforces:
1. Zero `experiment_id` overlap across splits.
2. Zero `seed` overlap across splits.
3. Every record's `seed` falls strictly inside its split's `SPLIT_SEED_RANGES`.
4. All windows from a single experiment remain in a single `ExperimentTelemetryRecord` and never cross splits.
5. `train_fingerprint_model` rejects any record with `split != "train"`; `evaluate_fingerprint_model` rejects any record with `split != "evaluation"`.
