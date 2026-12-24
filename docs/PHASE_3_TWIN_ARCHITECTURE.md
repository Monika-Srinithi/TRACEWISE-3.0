# TRACEWISE 3.0 – Phase 3 Twin Architecture

## 1. Module Layout (`tracewise/twin/`)

- `config.py`: Hypothesis registry (`NORMAL`, 5 single faults, 10 pair faults = 16 total), disjoint split seed ranges, categorical thresholds (`<2%` Stopped, `<70%` Down, `>140%` Up, else Flat).
- `schemas.py`: Typed Pydantic schemas (`TelemetrySample`, `ExperimentTelemetryRecord`, `FeatureVector`, `HypothesisFingerprint`, `HypothesisFitScore`, `FingerprintInferenceResult`).
- `data_collector.py`: `LivePlatformCollector` collecting real multi-process telemetry snapshots from `telemetry` (`/snapshot?refresh=true`) and `broker` (`/streams/shipment_events/metrics`) under controlled `FaultController` experiments.
- `feature_extractor.py`: `FeatureExtractor` extracting counter-derived rates, temporal summaries, slopes, cross-metric ratios, and categorical labels while preserving missingness (`None`).
- `dataset_builder.py`: `validate_split_isolation`, `save_dataset_split`, `load_dataset_split`.
- `fingerprint_model.py`: `TwinFingerprintModel` JSON-serializable model artifact.
- `training.py`: `train_fingerprint_model` (uses `train` split only).
- `inference.py`: `FingerprintInferenceEngine` (returns fit scores & distances with zero diagnosis decision or ground-truth access).
- `evaluation.py`: `evaluate_fingerprint_model` (uses held-out `evaluation` split only).
