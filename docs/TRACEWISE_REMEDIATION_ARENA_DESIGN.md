# TRACEWISE 3.0 — Remediation Assurance Arena Design
## Round 2 Advanced Differentiation Sprint

**Version:** `remediation-pkg-v1.0` (Arena Extension)  
**Service Host:** `tracewise/remediation/` on port **`8020`**  
**Scope:** Non-executing decision assurance, tournament comparison, simulated rollback readiness, cryptographic approval binding, Hypothesis Duel, and service blast-radius visualization.

---

## 1. Core Philosophy

Existing Level 01 & Level 02 modules establish *whether* a diagnosis is statistically supported, *whether* evidence is verified, and *whether* a single fix is safe in twin simulation. The **Remediation Assurance Arena** elevates TRACEWISE from single-fix checking to **rigorous, auditable, multi-candidate remediation decision assurance** without modifying any Phase 1–8 statistical algorithms, trained models, calibration data, or safety gates.

---

## 2. Five Integrated Capabilities

### Part 1 — Remediation Tournament (`tracewise/remediation/tournament.py`)
- Evaluates **multiple real compatible candidate interventions** from `INTERVENTION_CATALOGUE` (e.g., full vs. staged `restore_fraction=0.5`, single-component partial fixes on pair faults, `INT_AGGRESSIVE_BROKER_FLUSH`, and `INT_NEGATIVE_CONTROL_NOOP`).
- **Identical experimental controls:** same baseline `SimulationState`, exact same matched CRN random seeds (`seed`, `seed+1`, …, `seed+N-1`), exact same `n_repetitions`, and exact existing Phase 8 `evaluate_outcomes`, `evaluate_safety`, and `analyze_rehearsal`.
- **Hard Safety Veto:** Any candidate triggering `UNSAFE_IN_SIMULATION` / `UNSAFE_INTERVENTION` or listed in `EXCLUDED_INTERVENTIONS` is strictly **vetoed** regardless of expected benefit.
- **Transparent Pareto Comparison (zero arbitrary LLM scores):**
  - Objectives: maximize `expected_benefit` (mean normalized improvement across fault-primary metrics), minimize `max_side_effect_risk` (worst normalized exceedance relative to safe envelope), minimize `uncertainty_width` (mean paired 95% CI half-width), minimize `resource_cost`.
  - Deterministic tie-break among Pareto-optimal eligible candidates: `(-expected_benefit, max_side_effect_risk, resource_cost, candidate_key)`.
- **Fail-Closed `NO_RECOMMENDATION`:** Returned whenever Phase 5/7 gates fail, `n_repetitions < min_repetitions`, or zero candidates survive efficacy and hard safety checks.

### Part 2 — Simulated Rollback Readiness (`tracewise/remediation/rollback_simulator.py`)
- Rehearses reverting a simulated intervention back to the pre-intervention baseline state under matched CRN seeds inside the isolated `CounterfactualTwinRuntime`.
- Reports four honest statuses:
  - `ROLLBACK_VERIFIED_IN_SIMULATION` — reverted twin means remain within safe latency (`±50.0 ms`), error/DLQ (`±0.03`), and backlog (`±3.0`) envelopes.
  - `ROLLBACK_FAILED` — residual deviation exceeds safe envelope (e.g., `INT_AGGRESSIVE_BROKER_FLUSH` or explicit `residual_spike_ms > 50.0 ms`).
  - `ROLLBACK_UNVERIFIED` — insufficient repetitions (`< min_repetitions`).
  - `PLAN_ONLY` — no eligible verified fault/intervention for simulation.
- **Honest Disclaimer:** Explicitly states that stateless Gaussian CRN twin rollback is **NOT** production rollback validation and cannot capture irreversible DB writes, DLQ records, or in-flight bursts.

### Part 3 — Evidence-to-Action Assurance Passport (`tracewise/remediation/assurance_passport.py`)
- Reuses Phase 7's `canonicalize_mapping` and `sha256_hex` (`canon-v1.0`).
- Cryptographically binds deterministic package facts: experiment/workflow IDs, verified root cause, diagnosis status, posterior, prediction set, sorted evidence IDs, Phase 7 manifest hash, tournament summary, selected recommendation, counterfactual summary, risks, side effects, blast radius, preconditions, validation procedure, acceptance criteria, monitoring requirements, rollback triggers/procedure, rollback readiness report, and `execution_status_invariant = "NOT_EXECUTED"`.
- **Excludes** mutable review fields and non-authoritative `llm_narrative` so narrative wording changes never masquerade as technical tampering.
- **Hash-Bound Human Approval & Automatic Invalidation:**
  - Recording a human decision stores `bound_passport_hash = current_hash` (optional `expected_passport_hash` returns `HTTP 409 Conflict` if stale).
  - Modifying technical package fields recomputes `passport_hash`, invalidates prior approval (`approval_invalidated=True`, status reset to `PENDING_HUMAN_APPROVAL`, `human_approver=None`), and logs `APPROVAL_INVALIDATED_PACKAGE_MODIFIED` in the immutable SQLite audit table.

### Part 4 — Hypothesis Duel (`frontend/src/components/HypothesisDuelView.tsx`)
- Uses real Phase 4 posteriors, Phase 5 Mahalanobis distances & conformal p-values, actual Phase 4 `evidence_report` (supporting/contradicting/missing features), and live `POST /api/investigation/plan` + `POST /api/investigation/execute`. Zero fabricated reasoning.

### Part 5 — Blast-Radius Dependency View (`frontend/src/components/BlastRadiusView.tsx`)
- Renders the real directed `logistics_platform` topology (`producer:8001` → `broker:8002` → `consumer:8003` → `schema_validator:8004` & `processor:8005`, scraped read-only by `telemetry:8006`).
- Clearly distinguishes **Direct Fault Target**, **Inferred Downstream Dependencies**, **Observed Live Telemetry**, and **Unknown / Unmodeled Impact Areas**.

---

## 3. Permanent Non-Execution Guarantee

All Round 2 extensions preserve:
- Mandatory terminal state: `PENDING_HUMAN_APPROVAL`
- Supported human actions: `APPROVE`, `REJECT`, `REQUEST_MODIFICATIONS` (bound to exact passport SHA-256)
- Permanent `execution_status`: **`NOT_EXECUTED`** (enforced by Pydantic validator + SQLite `CHECK` constraints + AST isolation test)
