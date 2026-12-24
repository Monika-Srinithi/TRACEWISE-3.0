# Phase 8 — Counterfactual Fix Rehearsal Architecture

## 1. Overview

Phase 8 implements `tracewise/counterfactual/` as an isolated, evidence-gated **Counterfactual Fix Rehearsal Engine**. It evaluates proposed corrective interventions in a learned operational twin (`TwinFingerprintModel` from Phase 3) before any human operator or external workflow considers acting on a diagnosis.

## 2. Module Layout

- `config.py`: `CounterfactualConfig` and `DEFAULT_CONFIG` (`simulation_version="cf-sim-v1.0"`, repetition counts, safety tolerances, effect-size threshold, manifest requirement).
- `schemas.py`: Typed Pydantic models (`SafetyVerdict`, `InterventionDecision`, `InterventionDefinition`, `SimulationState`, `SimulationObservation`, `SimulationOutcome`, `MetricComparison`, `SafetyAssessment`, `CounterfactualResult`, `RehearsalRequest`, `RehearsalReport`).
- `intervention_catalogue.py`: `INTERVENTION_CATALOGUE` and `INTERVENTION_BY_ID` (8 simulated interventions covering all 5 single faults, multi-component pair fixes, negative control no-op, and an intentionally unsafe aggressive broker flush).
- `intervention_validator.py`: `validate_intervention_proposal()` checking diagnosis eligibility, Phase 7 gate status, catalogue membership, parameter bounds, and hypothesis support.
- `simulation_state.py`: `create_initial_state()`, `clone_state_for_intervention()`, `parse_active_faults()` guaranteeing baseline immutability.
- `counterfactual_runtime.py`: `CounterfactualTwinRuntime` sampling correlated 10-feature vectors in standardized `z`-space via Common Random Numbers (CRN).
- `baseline_runner.py` & `intervention_executor.py`: Matched-seed paired simulation runners.
- `outcome_evaluator.py`: Paired differences, 95% t-confidence intervals, and Cohen's $d$ effect sizes.
- `safety_evaluator.py`: Hard safety bounds against both pre-intervention baseline and normal operating envelope.
- `counterfactual_analyzer.py`: Decision synthesis (`REHEARSAL_APPROVED`, `REHEARSAL_REJECTED`, `REHEARSAL_INCONCLUSIVE`, `UNSAFE_INTERVENTION`).
- `rehearsal_controller.py`: End-to-end orchestration gated by Phase 7 `verify_integrity()`.
- `inference_service.py`: FastAPI endpoints under `/counterfactual/*`.
- `evaluation.py`: Offline controlled evaluation across 31 structured test scenarios.
