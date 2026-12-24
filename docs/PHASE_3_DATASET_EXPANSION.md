# TRACEWISE 3.0 – Phase 3 Dataset Expansion

## 1. Original Baseline vs. Expanded Live Dataset

All original Phase 3 baseline datasets (`data/twin/datasets/`) and model artifacts (`artifacts/twin/`) were **preserved untouched**.

| Dataset | Split | Runs / Hypothesis | Total Runs | ID Prefix | Seed Range |
|---|---|---|---|---|---|
| **Original Baseline** | `train` | 3 | 48 | `EXP_TRN_` | `10000–10047` |
| **Original Baseline** | `calibration` | 2 | 32 | `EXP_CAL_` | `20000–20031` |
| **Original Baseline** | `evaluation` | 2 | 32 | `EXP_EVL_` | `30000–30031` |
| **Expanded Dataset** | `train` | **10** | **160** | `EXP_TRN_` | `11000–11159` |
| **Expanded Dataset** | `calibration` | **5** | **80** | `EXP_CAL_` | `21000–21079` |
| **Expanded Dataset** | `evaluation` | **10** | **160** | `EXP_EVL_` | `31000–31159` |

- **Total Expanded Experiments Collected:** **400** genuine live multi-process experiments across all 16 classes (`NORMAL` + 5 single + 10 pair).
- **Manifest Verification (`artifacts/twin_v2/dataset_manifest.json`):**
  - `leakage_free`: `true`
  - `cross_dataset_experiment_id_overlap`: `0`
  - `cross_dataset_seed_overlap`: `0`
