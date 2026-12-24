# TRACEWISE 3.0 — Final Master Project Report

**Project:** TRACEWISE 3.0 — Calibrated Differential Reenactment for Root-Cause Diagnosis  
**Context:** IITM FedEx SMART Center Hackathon 2027, Level 01 — Detection and Root Cause Diagnosis  
**Consolidation Date:** 2026-12-21  
**Verified Status:** Phases 0–8 Complete (`62 passed, 0 failed, 1 warning` across `tests/phase1`–`tests/phase8`); Phase 8 Audited (**APPROVED WITH LIMITATIONS**); Phases 9–10 Pending (Future Work)

---

## 1. Project Overview and Problem Statement

Modern distributed data platforms routinely fail through interacting bottlenecks—such as producer throttling, broker queue backlogs, consumer slowdowns, schema validation corruption, and downstream processor saturation—or through previously unseen failure modes. Conventional monitoring dashboards and LLM-based root-cause analysis (RCA) assistants suffer from three critical failure modes:
1. **Closed-world overconfidence:** Classifiers or LLMs assign high confidence to the "best-fitting" known fault even when the true cause is absent from the hypothesis space.
2. **Unverified evidence claims:** Diagnostic explanations cite unverified, duplicated, or post-hoc telemetry without cryptographic traceability or necessity checks.
3. **Unsafe remediation proposals:** Recommended fixes are proposed without rehearsing whether they resolve the fault or trigger downstream regressions.

**TRACEWISE 3.0** addresses these challenges by combining a live microservices logistics platform, an isolated fault-injection and ground-truth subsystem, learned operational twin fingerprints, covariance-aware Bayesian diagnosis, finite-sample class-conditional conformal abstention, information-gain adaptive investigation, SHA-256 evidence commitments with necessity testing, and an isolated counterfactual fix rehearsal engine.

---

## 2. Research Gap and Motivation

- **Naive Marginal Likelihoods vs. Correlated Telemetry:** Platform metrics (e.g., broker backlog, consumer p99 latency, processor p99 latency) are strongly correlated; assuming conditional independence distorts posterior confidence.
- **High Posterior $\neq$ Compatibility:** A Bayesian posterior sums to 1 over known hypotheses, so an out-of-model fault (e.g., triple fault or missing validator) can receive a high posterior for an incorrect known class.
- **Passive vs. Active Diagnosis:** Ambiguous conformal prediction sets require targeted, non-redundant read-only queries ranked by expected entropy reduction rather than arbitrary or duplicate polling.
- **Diagnosis $\neq$ Safe Intervention:** Fixing one bottleneck (e.g., aggressive unthrottled broker flushing) can overload downstream processors.

---

## 3. Research Objectives

1. Build a genuinely running multi-service logistics data platform with real inter-service HTTP/stream communication, telemetry, and OpenTelemetry-compatible trace correlation.
2. Build an isolated, deterministic fault-injection controller and separated `ground_truth.db` for 5 single faults and all 10 pair-fault combinations.
3. Learn steady-state operational twin fingerprints from independent live experiments with strict train/calibration/evaluation split isolation.
4. Implement covariance-aware Bayesian differential diagnosis over all 16 hypotheses (`NORMAL` + 5 single + 10 pair faults).
5. Implement finite-sample class-conditional conformal abstention and unknown-fault detection.
6. Implement an expected information gain (EIG) investigation planner with strictly read-only connectors.
7. Implement evidence-ID validation, provenance verification, SHA-256 hash-chain manifests, and leave-one-out necessity testing.
8. Implement an isolated counterfactual fix rehearsal engine with hard safety constraints.

---

## 4. Proposed TRACEWISE 3.0 Solution

TRACEWISE 3.0 implements an eight-stage pipeline (`Phase 1` through `Phase 8`) grounded in the central decision principle:

> *A root cause is accepted only when it has verified evidence provenance and integrity, passes finite-sample conformal compatibility against learned twin distributions (rejecting ambiguous or out-of-model behaviour), and—before any intervention is endorsed—demonstrates statistically significant target improvement without hard safety violations in isolated counterfactual rehearsal.*

---

## 5. Detailed Architecture Across All Eight Phases

| Phase | Module / Directory | Core Responsibility | Status |
|---|---|---|---|
| **Phase 0** | `docs/` | Workspace audit, architecture & limitation baseline | **DONE** |
| **Phase 1** | `logistics_platform/` | 6-service FastAPI logistics platform, SQLite stream/DB adapters, telemetry, native multi-process runner, Docker Compose config | **DONE** |
| **Phase 2** | `fault_injector/` | Deterministic fault-injection controller, 5 single + 10 pair faults, isolated `ground_truth.db`, crash/restart recovery | **DONE** |
| **Phase 3** | `tracewise/twin/` | Feature extraction (`twin-feat-v1.0`, 10 features), shrinkage covariance `TwinFingerprintModel` (`twin-fp-v2-calibrated`) | **DONE** |
| **Phase 4** | `tracewise/diagnosis/` | Uniform/custom priors, covariance-aware Gaussian log-likelihood, log-sum-exp Bayesian posterior over 16 hypotheses | **DONE (APPROVED)** |
| **Phase 5** | `tracewise/abstention/` | Mahalanobis nonconformity, class-conditional finite-sample conformal p-values, prediction sets, unknown-fault gate | **DONE (APPROVED)** |
| **Phase 6** | `tracewise/investigation/` | 15-bin Gaussian CDF EIG planner, cost-aware ranking, 8 strictly read-only connectors | **DONE (APPROVED)** |
| **Phase 7** | `tracewise/evidence_verification/` | Evidence-ID & provenance checks, `canon-v1.0` canonicalization, SHA-256 hash-chain manifests, leave-one-out necessity gate | **DONE (APPROVED)** |
| **Phase 8** | `tracewise/counterfactual/` | Isolated CRN twin simulation (`cf-sim-v1.0`), paired outcome & hard safety evaluators, Phase 7 manifest-gated rehearsal API | **DONE (APPROVED WITH LIMITATIONS)** |
| **Phases 9–10** | — | Adversarial/prompt-injection security suite, Baselines A–F benchmark, React/TS dashboard | **Pending (Future Work)** |

---

## 6. Technical Explanation of Every Phase

### Phase 1 — Live Operational Data Platform
Six independent FastAPI services run as separate OS processes via `scripts/run_local_platform.py`: Shipment Producer, Event Broker (with SQLite-backed stream persistence), Shipment Consumer, Schema Validator, Operational Processor, and Telemetry/Health Aggregator, propagating `traceparent` headers and recording p50/p95/p99 latencies, throughput, queue backlog, and error rates.

### Phase 2 — Fault Injection Controller & Ground-Truth Store
Exposes a FastAPI controller (`CREATED -> VALIDATED -> RUNNING -> STOPPING -> COMPLETED`, plus `FAILED`, `CANCELLED`, `RECOVERY_REQUIRED`) supporting 5 single faults (`producer_slowdown`, `broker_backlog`, `consumer_slowdown`, `schema_corruption`, `processor_slowdown`) and all $\binom{5}{2} = 10$ pair faults. Ground-truth labels are stored exclusively in `ground_truth.db`, inaccessible to diagnosis agents and read-only connectors.

### Phase 3 — Learned Twin Fingerprint Engine
Extracts 10 standardized operational features (`MODEL_FEATURES`, `twin-feat-v1.0`) from live platform runs: `producer_gen_rate`, `validator_invalid_rate`, `broker_dead_letter_rate`, `broker_pending_count__mean`, `broker_pending_count__slope`, `consumer_latency_p99_ms__max`, `validator_error_rate__mean`, `processor_latency_p99_ms__max`, `processor_to_consumer_latency_ratio`, and `unhealthy_service_count__mean`. Learns per-hypothesis mean vectors and shrinkage-regularized covariance matrices (`twin-fp-v2-calibrated`).

### Phase 4 — Bayesian Differential Diagnosis Engine
Computes log-likelihoods $\log P(E \mid H_i)$ using the learned multivariate Gaussian fingerprints (handling missing features by marginalizing to observed dimensions) and normalizes posteriors over all 16 hypotheses in log-space via log-sum-exp.

### Phase 5 — Conformal Abstention & Unknown-Fault Gate
Uses Mahalanobis norm nonconformity scores calibrated on an independent 320-run live cohort (20 runs per hypothesis, seeds `41000`–`41319`, frozen model SHA-256 `2309a28c...`). Computes class-conditional finite-sample conformal p-values and outputs `ACCEPTED_KNOWN_DIAGNOSIS` (singleton set), `AMBIGUOUS_DIAGNOSIS` (multi-hypothesis set), `UNKNOWN_OR_OUT_OF_MODEL` (empty set), or `INSUFFICIENT_EVIDENCE`.

### Phase 6 — Information-Gain Investigation Planner & Read-Only Connectors
For ambiguous cases, ranks feasible read-only queries by Expected Information Gain $\mathrm{IG}(Q) = H(H \mid E) - \mathbb{E}_o[H(H \mid E, o)]$ using 15-bin Gaussian CDF discretization and cost-aware utility, executing through read-only HTTP/SQLite connectors (`query_only=ON`). Preserves an explicit `conformal_guarantee_preserved=False` flag whenever adaptive queries are executed, as passive conformal guarantees do not transfer automatically to adaptive stopping.

### Phase 7 — Evidence-ID Verification Gate, Necessity Test & Hash Commitments
Validates evidence IDs and provenance, serializes records deterministically (`canon-v1.0`, UTC ISO timestamps, 8-decimal float rounding, NaN/Inf rejection), builds SHA-256 hash-chain `EvidenceManifest` objects (`commit-v1.0`), and classifies each evidence item via leave-one-out Bayesian sensitivity (`NECESSARY`, `CONTRIBUTING`, `REDUNDANT`, `IRRELEVANT`, `CONTRADICTORY`, `INCONCLUSIVE`).

### Phase 8 — Counterfactual Fix Rehearsal
Before any remediation is endorsed, `RehearsalController` verifies the Phase 7 `EvidenceManifest`, checks diagnosis eligibility (`VERIFIED_DIAGNOSIS` only), clones an immutable `SimulationState`, and runs $N$ matched-seed Common Random Numbers (CRN) repetitions in `CounterfactualTwinRuntime` (`cf-sim-v1.0`). Paired $t$-intervals and Cohen's $d$ quantify efficacy, while `safety_evaluator.py` blocks any intervention violating hard latency, error-rate, backlog, throughput, or service-health limits anchored to `max(baseline_mean, normal_mean)` (or `min(...)` for throughput).

---

## 7. Algorithms, Mathematical Formulations, and Decision Policies

- **Bayesian Posterior (Phase 4):** $\log P(H_i \mid E) = \log P(E \mid H_i) + \log P(H_i) - \operatorname{logsumexp}_j(\log P(E \mid H_j) + \log P(H_j))$.
- **Class-Conditional Conformal p-value (Phase 5):** Finite-sample plus-one rank $p_h(x) = \frac{1 + |\{j \in \mathcal{C}_h : s(x_j, h) \ge s(x, h)\}|}{1 + |\mathcal{C}_h|}$ with conservative tie handling and prediction set $\Gamma_\alpha(x) = \{h : p_h(x) > \alpha\}$.
- **Expected Information Gain (Phase 6):** $\mathrm{IG}(Q) = H(H \mid E) - \sum_{b=1}^{15} P(o_b \mid E, Q)\, H(H \mid E, o_b)$.
- **Paired Counterfactual Comparison (Phase 8):** $d_i = x_{\text{cf}, i} - x_{\text{base}, i}$, 95% CI $\bar{d} \pm t_{0.975, N-1} \frac{s_d}{\sqrt{N}}$, Cohen's $d = \bar{d} / s_d$, requiring $|d| \ge 0.25$ on a fault-primary metric and zero hard safety violations.

---

## 8. Complete Technology Stack

- **Language & Runtime:** Python 3.11.9 (`pyproject.toml` requires `>=3.11`)
- **Web & APIs:** FastAPI, Uvicorn, Pydantic v2, Starlette `TestClient`
- **Scientific Computing:** NumPy, SciPy (`scipy.stats`)
- **Persistence & Messaging:** SQLite (with `query_only=ON` read-only connectors), SQLAlchemy-compatible adapters, Docker Compose template (`platform/docker-compose.yml` for PostgreSQL, Redis, Prometheus, Loki, Tempo, Grafana)
- **Testing:** `pytest` 9.1.1 (`pytest-asyncio`, `anyio`)

---

## 9. Data Collection and Experimental Methodology

- **Phase 3 Baseline vs. Expanded Live Datasets (`artifacts/twin_v2/dataset_manifest.json`):**
  - Original Phase 3 baseline: 112 live experiments (48 train, 32 calibration, 32 evaluation).
  - Expanded Phase 3 v2 dataset: **400 unique live experiments** across 16 hypotheses (160 train, 80 shrinkage-calibration, 160 held-out evaluation).
- **Phase 5 Independent Conformal Cohort (`artifacts/abstention/phase5_evaluation_report.json`):**
  - **320 independent live calibration runs** (20 per hypothesis, seeds `41000`–`41319`, `EXP_CCAL_0000_41000`–`EXP_CCAL_0319_41319`).
  - **20 unknown-fault live runs** across 4 unseen scenarios (5 each): `UNKNOWN::extreme_processor_regime`, `UNKNOWN::oscillating_latency`, `UNKNOWN::triple_fault`, `UNKNOWN::validator_unavailable`.

---

## 10. Training, Calibration, and Evaluation Separation

- **Zero Experiment/Seed Overlap:** Training (160 runs), shrinkage calibration (80 runs), conformal calibration (320 runs), and held-out evaluation (160 known + 20 unknown runs) use disjoint experiment IDs and seed ranges.
- **No Evaluation Leakage:** Held-out evaluation sets are never used to fit covariance shrinkage, conformal quantiles, or safety thresholds.

---

## 11. Experimental Results with Actual Measured Values

### Phase 3 — Twin Fingerprints (`artifacts/twin_v2/evaluation_report_v2.json`, $n=160$)
- Nearest-fingerprint match rate: **0.7937** (`79.37%`)
- Normal vs. Fault separation: mean normal fit on `NORMAL` = **0.5226**, on faults = **0.0113**
- Single vs. Pair mode separability: **0.8933**

### Phase 4 — Bayesian Diagnosis (`artifacts/diagnosis/phase4_evaluation_report.json`, $n=160$)
- Covariance Gaussian (Uniform Prior): Top-1 accuracy **0.7937** (95% Wilson CI `[0.7245, 0.8492]`), Top-3 accuracy **0.9313**, Multiclass Log Loss **1.0192**, Brier Score **0.266**, ECE **0.0969**.
- Marginal Independent Baseline (Uniform Prior): Top-1 **0.7875**, Top-3 **0.9313**, Log Loss **1.0761**, Brier **0.2763**, ECE **0.1119**.

### Phase 5 — Conformal Abstention (`artifacts/abstention/phase5_evaluation_report.json`, $\alpha = 0.05$)
- **Known cohort ($n=160$):** Acceptance rate **0.0875** (`14/160` singleton sets), Accepted accuracy **1.0** (`14/14`), Selective risk **0.0**, Empirical marginal coverage **0.9812** (Wilson 95% CI `[0.9463, 0.9936]`), Mean prediction set size **5.7375**, Known-to-unknown false rejection **0.0**, Mean decision latency **10.333 ms**.
- **Unknown cohort ($n=20$):** Total unknown abstention rate **1.0** (`20/20`), Strict `UNKNOWN_OR_OUT_OF_MODEL` detection rate **0.75** (`15/20`; `5/5` on `extreme_processor_regime`, `oscillating_latency`, `validator_unavailable`, and `0/5` strict / `5/5` `AMBIGUOUS_DIAGNOSIS` on `triple_fault`), Unknown false-acceptance rate **0.0** (Wilson 95% CI `[0.0, 0.1611]`), compared to **1.0 (100%)** unknown false acceptance in Phase 4 without abstention.

### Phase 6 — Adaptive Investigation (`artifacts/investigation/phase6_evaluation_report.json`)
- **IG-only & Cost-aware IG ($n=160$ known):** Mean queries **1.8125**, Mean total cost **2.5**, Mean latency **35.312 ms**, Mean entropy reduction **0.5486 nats** (**0.3027 nats/query**), Spearman correlation (predicted vs. actual IG) **0.7538**, MAE **0.1253 nats**, Duplicate/overlapping observations **0**.
- **Baselines:** Random (**3.85** queries, **6.315** cost, **0.1425 nats/query**); Fixed-priority (**3.8375** queries, **5.72** cost, **0.1427 nats/query**).

### Phase 7 — Evidence Verification (`artifacts/evidence_verification/phase7_evaluation_report.json`)
- **Known valid ($n=140$):** ID validation accuracy **1.0**, Provenance accuracy **1.0**, Hash manifest verification accuracy **1.0**, False integrity failure rate **0.0**, Mean latency **11.577 ms**.
- **Gate distribution ($n=140$):** `INCONCLUSIVE_VERIFICATION`: **130**, `VERIFIED_DIAGNOSIS`: **8**, `DIAGNOSIS_NOT_SUPPORTED`: **2**.
- **Synthetic mutation suite ($n=20$ per type, 60 total):** Tampering detection **1.0** (Wilson 95% CI `[0.8389, 1.0]`), Duplicate ID detection **1.0**, Invalid provenance detection **1.0**.
- **Unknown preservation ($n=20$):** Unknown false acceptance **0.0** (`15` `UNKNOWN_OR_OUT_OF_MODEL`, `5` `INCONCLUSIVE_VERIFICATION`).

### Phase 8 — Counterfactual Rehearsal (`artifacts/counterfactual/phase8_evaluation_report.json`)
- **Controlled offline evaluation:** **31 / 31 cases passed (100%)** across 16 distinct underlying scenarios (5 single faults, 10 pair faults, 1 unknown scenario): `5/5` single-fault approvals, `10/10` pair-fault approvals, `5/5` no-op rejections, `5/5` wrong-target rejections, `2/2` unsafe side-effect rejections (`UNSAFE_INTERVENTION`), `2/2` unsupported diagnosis rejections, `1/1` out-of-bounds parameter rejection, `1/1` tampered manifest rejection.

---

## 12. Comparison Between Baseline and Proposed Approaches

- **Phase 4 vs. Marginal Baseline:** Covariance-aware Gaussian Bayes improves multiclass log loss (`1.0192` vs. `1.0761`), Brier (`0.266` vs. `0.2763`), and ECE (`0.0969` vs. `0.1119`).
- **Phase 5 vs. Phase 4:** Eliminates closed-world unknown false acceptance (`0.0` vs. `1.0`) and raises accepted known accuracy to `1.0` (at `0.0875` singleton acceptance coverage under overlapping fault fingerprints).
- **Phase 6 vs. Random / Fixed-Priority:** Halves query count (`1.8125` vs. `3.85` / `3.8375`) and more than doubles entropy reduction per query (`0.3027` vs. `0.1425` / `0.1427` nats/query).

---

## 13. Security, Evidence Integrity, and Isolation Mechanisms

- **Ground-Truth Isolation:** `ground_truth.db` is strictly separated from operational telemetry, Phase 6 read-only connectors, and Phase 8 counterfactual simulation.
- **Read-Only Connectors:** Phase 6 SQLite connectors enforce `query_only=ON` and HTTP GET-only access.
- **Cryptographic Commitments:** Phase 7 binds evidence records via `canon-v1.0` canonicalization and SHA-256 hash-chain manifests.
- **Counterfactual Isolation:** Phase 8 AST tests enforce zero imports of `fault_injector`, `ground_truth`, `logistics_platform.services`, `httpx`, `requests`, `sqlite3`, or `sqlalchemy`, and every report carries an explicit non-authorization disclaimer.

---

## 14. Counterfactual Intervention Evaluation

Evaluated in `tracewise/counterfactual/evaluation.py` with 10 matched-seed CRN repetitions per simulated case. Anchoring safety checks to `max(baseline_mean, normal_mean)` (and `min(...)` for throughput) prevents normal load restoration (e.g., `producer_slowdown` -> `NORMAL` raising consumer p99 latency back to normal) from triggering false safety violations, while still blocking `INT_AGGRESSIVE_BROKER_FLUSH` (`+87.41 ms` above safe envelope).

---

## 15. Research Contributions and Defensible Novelty Claims

See [TRACEWISE_3_RESEARCH_CONTRIBUTIONS.md](file:///d:/Projects/TRACEWISE%203.0/docs/TRACEWISE_3_RESEARCH_CONTRIBUTIONS.md) for the itemized, evidence-bounded contributions.

---

## 16. Limitations and Future Scope

**Preserved Known Limitations (`docs/KNOWN_LIMITATIONS.md`):**
1. **Docker unavailable on host:** Native multi-process runner used locally; `platform/docker-compose.yml` is prepared for containerized deployment.
2. **Adaptive conformal scope (Phase 6):** Finite-sample conformal guarantees hold for passive full-coverage runs (`conformal_guarantee_preserved=True`), not after adaptive query selection (`conformal_guarantee_preserved=False`).
3. **Local SQLite hash anchoring (Phase 7):** Tamper-evident against partial edits, not against full root SQLite write compromise; 8-decimal canonical rounding intentionally collides sub-`5e-9` differences.
4. **Phase 8 simulation fidelity & CRN variance:** `CounterfactualTwinRuntime` is a steady-state Gaussian feature-vector simulator, not a discrete-event queueing twin; CRN reduces paired variance $s_d$ and inflates Cohen's $d$; `REHEARSAL_APPROVED` never authorizes automatic live execution.

**Explicit Future Work (Not Yet Implemented):**
- **Phase 9:** Adversarial prompt-injection & security hardening suite.
- **Phase 10:** Benchmark comparison against Baselines A–F, React/TypeScript operator dashboard, and containerized Docker Compose deployment.

---

## 17. Complete Implementation and Testing Summary

- **Full Phase 1–8 Regression Command:** `pytest tests/phase1 tests/phase2 tests/phase3 tests/phase4 tests/phase5 tests/phase6 tests/phase7 tests/phase8 -v`
- **Observed Result:** **62 passed, 0 failed, 1 warning** in **121.94s (0:02:01)** (warning: Starlette `TestClient` `httpx` deprecation).

---

## 18. End-to-End Workflow

1. **Live Telemetry & Faults (Phases 1–2):** Microservices emit traced events; controlled faults are injected with isolated ground truth.
2. **Twin & Bayesian Inference (Phases 3–4):** Features (`twin-feat-v1.0`) feed covariance-aware Bayesian diagnosis over 16 hypotheses.
3. **Conformal Gate & EIG Investigation (Phases 5–6):** Mahalanobis conformal p-values accept singletons, reject unknowns, or trigger read-only EIG queries for ambiguous sets.
4. **Evidence Verification (Phase 7):** Evidence IDs, provenance, SHA-256 hash-chain manifests, and leave-one-out necessity are verified.
5. **Counterfactual Rehearsal (Phase 8):** `VERIFIED_DIAGNOSIS` + verified `EvidenceManifest` enter CRN twin rehearsal to approve safe, effective interventions or reject no-ops/unsafe fixes before human review.
