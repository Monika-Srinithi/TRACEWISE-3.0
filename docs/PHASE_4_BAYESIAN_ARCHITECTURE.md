# TRACEWISE 3.0 – Phase 4 Bayesian Architecture

## 1. Module Layout (`tracewise/diagnosis/`)

- `config.py`: `DiagnosisConfig` (default model `artifacts/twin_v2/twin_fingerprint_model_v2.json`, `temporal_window_size=3`, `min_observation_coverage=0.30`).
- `schemas.py`: `DiagnosisRequest`, `DiagnosisResponse`, `HypothesisPosterior`, `EvidenceExplanation`, `FeatureEvidenceItem`.
- `priors.py`: `build_priors` (`uniform`, `operational`, `custom`) and `validate_priors`.
- `likelihood.py`: `LikelihoodEstimator` supporting `covariance_gaussian` (Cholesky/slogdet multivariate Gaussian) and `marginal_independent` (ablation baseline).
- `posterior.py`: `compute_posterior` (log-sum-exp normalization, probability axiom validation, Shannon entropy, top1-top2 margin).
- `evidence_analyzer.py`: `analyze_evidence` (per-feature $z$-scores for supporting/contradicting features, distinguishing features vs runner-up, competing hypotheses).
- `bayesian_engine.py`: `BayesianDiagnosisEngine` (non-overlapping temporal window aggregation, coverage guard returning `INSUFFICIENT_EVIDENCE`).
- `inference_service.py`: Read-only FastAPI service (`POST /diagnose`, `POST /diagnose/batch`, `GET /diagnose/model-info`, `GET /health`).
- `evaluation.py`: `evaluate_bayesian_engine` and `run_ablation_suite`.

## 2. Security & Ground-Truth Isolation

`tracewise/diagnosis/` has zero imports from `fault_injector`, zero access to `ground_truth.db`, and zero write/control endpoints.
