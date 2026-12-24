# TRACEWISE 3.0 – Phase 5 Abstention Architecture

## 1. Module Layout (`tracewise/abstention/`)

- `config.py`: `AbstentionConfig` (`significance_level=0.05`, `posterior_accept_threshold=0.80`, `min_observation_coverage=0.30`, frozen model `twin_fingerprint_model_v2.json`).
- `schemas.py`: `DecisionStatus` (`ACCEPTED_KNOWN_DIAGNOSIS`, `NORMAL_OPERATION`, `AMBIGUOUS_DIAGNOSIS`, `UNKNOWN_OR_OUT_OF_MODEL`, `INSUFFICIENT_EVIDENCE`), `CalibrationManifest`, `CalibrationArtifact`, `VerifiedDiagnosisResponse`.
- `nonconformity.py`: `NonconformityScorer` (`mahalanobis_norm` primary, `neg_log_likelihood_per_dim` ablation).
- `calibration.py`: Independent calibration artifact builder, SHA-256 model integrity hashing, JSON persistence.
- `conformal_engine.py`: Class-conditional finite-sample p-values with `+1` correction and conservative/midpoint tie handling.
- `prediction_set.py`: Prediction set builder ($p_H > \alpha$) and cardinality classification (`EMPTY`, `SINGLETON`, `MULTIPLE`).
- `unknown_detector.py`: Separates `INSUFFICIENT_EVIDENCE` (low coverage) from `UNKNOWN_OR_OUT_OF_MODEL` (adequate coverage + empty prediction set).
- `decision_policy.py`: Deterministic dual-gate policy requiring both singleton conformal compatibility AND Phase 4 Bayesian posterior $\ge 0.80$.
- `abstention_gate.py`: `VerifiedDiagnosisGate` enforcing model version + SHA-256 checks.
- `evaluation.py` & `inference_service.py`: Read-only FastAPI endpoints (`/diagnose/verified`, `/diagnose/verified/batch`, `/abstention/model-info`, `/abstention/calibration-info`, `/health`).
