# TRACEWISE 3.0

**Calibrated Differential Reenactment for Evidence-Verified Root-Cause Diagnosis, Remediation Assurance & Human-Controlled Approval**

*IITM FedEx SMART Center Hackathon 2027 — Level 01 & Level 02 Complete Solution*

TRACEWISE 3.0 is an evidence-driven, uncertainty-aware operational fault detection, root-cause diagnosis (RCA), remediation rehearsal, and human-approval platform for distributed logistics microservices. Instead of trusting closed-world classifiers or ungrounded LLM outputs, it combines live telemetry, learned operational twin fingerprints, covariance-aware Bayesian inference, finite-sample conformal abstention, expected information gain (EIG) active investigation, SHA-256 evidence verification, isolated counterfactual rehearsal, an 8-agent local Ollama orchestrator, and a **strictly non-executing** Phase 9 Remediation Assurance Arena & Human Approval Gate.

> **Core Safety Principle:** A root cause is accepted only when it has verified evidence provenance and SHA-256 integrity, passes finite-sample conformal compatibility (abstaining on ambiguous or out-of-model faults), and demonstrates safe simulated efficacy. **No remediation is ever executed automatically** — even after human approval, `execution_status` remains permanently **`NOT_EXECUTED`**.

---

## Submission Video & Supporting Deliverables

| Deliverable | Path | Spec |
| :--- | :--- | :--- |
| **Final Demo Video (Full HD)** | [`submission_video/TRACEWISE_3.0_Final_Submission_Video.mp4`](submission_video/TRACEWISE_3.0_Final_Submission_Video.mp4) | `1920×1080`, `30 fps`, H.264/AAC, `3:04`, `31.28 MB` |
| **Voice-Over Master Audio** | [`submission_video/TRACEWISE_3.0_Voiceover.wav`](submission_video/TRACEWISE_3.0_Voiceover.wav) | 48 kHz stereo PCM (`en-US-AndrewNeural`) |
| **Narration Script** | [`submission_video/TRACEWISE_3.0_Narration_Script.md`](submission_video/TRACEWISE_3.0_Narration_Script.md) | Scene-wise script & audit mapping |
| **Storyboard** | [`submission_video/TRACEWISE_3.0_Storyboard.md`](submission_video/TRACEWISE_3.0_Storyboard.md) | Visual, audio & overlay plan |
| **Subtitles** | [`submission_video/TRACEWISE_3.0_Subtitles.srt`](submission_video/TRACEWISE_3.0_Subtitles.srt) | Synchronized SRT captions |
| **Video QA Report** | [`submission_video/TRACEWISE_3.0_Video_Production_Report.md`](submission_video/TRACEWISE_3.0_Video_Production_Report.md) | Stream, audio & frame verification |

---

## System Architecture

```mermaid
flowchart LR
    subgraph Platform["Live Logistics Platform (Phases 1-2)"]
        P["Producer API :8001"] --> B["Event Broker :8002"]
        B --> C["Consumer :8003"]
        C --> V["Schema Validator :8004"]
        C --> O["Processor :8005"]
        P & B & C & V & O --> T["Telemetry Aggregator :8006"]
    end

    FI["Fault Injector :8007 (Isolated)"] -.->|"5 Single + 10 Pair Faults"| Platform
    FI --> GT[("ground_truth.db (Hidden)")]

    subgraph Core["Diagnostic & Verification Core (Phases 3-8)"]
        TW["Twin Fingerprints (Phase 3)"] --> BD["Bayesian Diagnosis :8014 (Phase 4)"]
        BD --> CF["Conformal Abstention :8015 (Phase 5)"]
        CF -->|"Ambiguous"| IG["EIG Investigation :8016 (Phase 6)"]
        IG -->|"Read-Only Connectors"| T
        IG --> EV["Evidence & Necessity Gate :8017 (Phase 7)"]
        CF -->|"Singleton"| EV
        EV --> CR["Counterfactual Rehearsal :8018 (Phase 8)"]
    end

    subgraph L2["Level 02 — Remediation Assurance & Approval (Phase 9)"]
        RM["Remediation Gate :8020"] --> TN["CRN Tournament & Pareto"]
        RM --> RB["Simulated Rollback Check"]
        RM --> AP["SHA-256 Assurance Passport"]
        RM --> HG["Human Gate · NOT_EXECUTED"]
    end

    AG["8-Agent Orchestrator :8019 (Ollama + SSE)"] <--> Core
    AG <--> L2
    UI["React/TypeScript Control Center :5173"] <--> AG & Platform & Core & L2
```

---

## Implemented Modules (Level 01, Level 02 & Round 2)

| Component | Directory | Responsibility | Port |
| :--- | :--- | :--- | :--- |
| **Phase 1 — Live Platform** | `logistics_platform/` | 6 FastAPI microservices, SQLite WAL stream persistence, `traceparent` tracing | `:8001–8006` |
| **Phase 2 — Fault Injector** | `fault_injector/` | Deterministic controller for 5 single + 10 pair faults, isolated `ground_truth.db` | `:8007` |
| **Phase 3 — Learned Twin** | `tracewise/twin/` | 10-feature (`twin-feat-v1.0`) shrinkage-covariance Gaussian model (`twin-fp-v2-calibrated`) | Library |
| **Phase 4 — Bayesian Diagnosis** | `tracewise/diagnosis/` | Log-space covariance-aware posterior over 16 hypotheses (`NORMAL` + 5 single + 10 pair) | `:8014` |
| **Phase 5 — Conformal Gate** | `tracewise/abstention/` | Finite-sample class-conditional Mahalanobis conformal abstention & unknown detection | `:8015` |
| **Phase 6 — EIG Investigation** | `tracewise/investigation/` | 15-bin Gaussian CDF Expected Information Gain planner + 8 read-only connectors | `:8016` |
| **Phase 7 — Evidence Gate** | `tracewise/evidence_verification/` | `canon-v1.0` canonicalization, SHA-256 hash-chain manifests, leave-one-out necessity | `:8017` |
| **Phase 8 — Counterfactual** | `tracewise/counterfactual/` | Isolated CRN twin fix rehearsal (`cf-sim-v1.0`) with hard safety envelopes | `:8018` |
| **8-Agent Orchestrator** | `tracewise/agents/` | 8 specialist Ollama agents (`qwen2.5:3b` default, `llama3.2:3b` fallback), SSE, dynamic Phase 6→7 evidence selector | `:8019` |
| **Phase 9 — Remediation Gate** | `tracewise/remediation/` | Fail-closed eligibility, 21-field approval package, immutable audit log, permanent `NOT_EXECUTED` | `:8020` |
| **Assurance Arena (Round 2)** | `tracewise/remediation/` | Matched-seed CRN **Tournament** (Pareto + safety veto), **Simulated Rollback**, **`canon-v1.0` SHA-256 Assurance Passport** | `:8020` |
| **Frontend Control Center** | `frontend/` | React 18 + TypeScript + Vite UI (`#16284C` / `#FFB547` / `#F7F2E8`), 12 views incl. **Hypothesis Duel**, **Blast Radius**, **Assurance Arena**, **Approval Package** | `:5173` |

### Key Level 02 & Round 2 Capabilities
- **Remediation Tournament (`tournament.py`):** Evaluates compatible interventions under identical baselines and CRN seeds, applies hard Phase 8 safety vetoes, and exposes non-dominated **Pareto-optimal** trade-offs (`POLICY DEFAULT` / `PARETO OPTIMAL`) for human judgment rather than fabricating a single score.
- **Rollback Readiness (`rollback_simulator.py`):** Simulates restoration on an isolated cloned state and honestly reports `ROLLBACK_VERIFIED_IN_SIMULATION`, `ROLLBACK_FAILED`, `ROLLBACK_UNVERIFIED`, or `PLAN_ONLY` *(stateless CRN twin only — not production rollback validation)*.
- **Evidence-to-Action Assurance Passport (`assurance_passport.py`):** Binds experiment, diagnosis, evidence manifest hash, tournament, rollback plan, and approval decision under a canonical SHA-256 hash. Technical edits invalidate prior approval and stale hashes return `HTTP 409 Conflict`.
- **Hypothesis Duel (`HypothesisDuelView.tsx`):** Side-by-side Phase 4 Bayesian posteriors vs. Phase 5 conformal p-values, supporting/contradicting/missing features, and Phase 6 next-best read-only query.
- **Blast Radius (`BlastRadiusView.tsx`):** Service dependency graph overlaid with live telemetry, clearly separating **Observed**, **Inferred Downstream**, and **Unknown/Unmodeled** scope.
- **Human Approval Gate (`ApprovalPackageView.tsx`):** Supports `APPROVE`, `REJECT`, and `REQUEST_MODIFICATIONS` with immutable SQLite audit triggers (`RAISE(ABORT)` on edit/delete). Even after approval, status is `APPROVED_NOT_EXECUTED` and **`execution_status` remains permanently `NOT_EXECUTED`**.

---

## Technology Stack

- **Backend:** Python `>=3.11`, FastAPI, Uvicorn, Pydantic v2, NumPy, SciPy, SQLAlchemy, SQLite WAL, `httpx`, `requests`, OpenTelemetry API/SDK
- **Local LLM:** Ollama (`http://127.0.0.1:11434`) running `qwen2.5:3b` (default) or `llama3.2:3b`
- **Frontend:** React 18, TypeScript 5.6, Vite 6, `lucide-react`
- **Testing:** `pytest`, `pytest-asyncio`

---

## Installation

### 1. Clone the Repository
```bash
git clone https://github.com/Monika-Srinithi/TRACEWISE-3.0.git
cd TRACEWISE-3.0
```

### 2. Python Environment & Dependencies
```bash
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# Linux / macOS:
# source .venv/bin/activate

pip install -r requirements-dev.txt
# Or install as an editable package with dev tools:
# pip install -e ".[dev]"
```

### 3. Frontend Dependencies
```bash
cd frontend
npm ci
cd ..
```

### 4. Local Ollama Model (Required for Live 8-Agent Workflow)
```bash
ollama pull qwen2.5:3b
```
*(Without Ollama, Phases 1–9 APIs, Assurance Arena, Hypothesis Duel, Blast Radius, Approval Package, and the entire test suite still run normally.)*

---

## Environment Configuration (Optional)

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `TW_FAULT_CONTROLLER_TOKEN` | Dev loopback-only default | Token for Phase 2 fault injection endpoints (`:8007`); non-loopback callers are rejected when unset |
| `VITE_FAULT_CONTROLLER_TOKEN` | `""` | Optional frontend token injected via Vite env (never hardcoded in source) |
| `TW_REMEDIATION_API_TOKEN` | Unset (loopback-only) | When set, mutating Phase 9 routes require `X-Remediation-Token` (`TOKEN_REQUIRED`); when unset, mutating routes strictly require loopback client hosts and report `auth_mode="LOCALHOST_DEMO_SELF_DECLARED"` |
| `TW_GROUND_TRUTH_DB` | `data/fault_injector/ground_truth.db` | Path to isolated ground-truth store |

---

## Running the Full 14-Service Stack

### Terminal 1 — All 14 Backend Services (`:8001–8007`, `:8014–8020`)
```powershell
python -m scripts.run_full_stack --data-dir data/local_runtime
```
*(Starts Producer, Broker, Consumer, Schema Validator, Processor, Telemetry, Fault Injector, Bayesian Diagnosis, Conformal Abstention, EIG Investigation, Evidence Verification, Counterfactual Rehearsal, 8-Agent Orchestrator, and Phase 9 Remediation Gate — all health-checked automatically; `Ctrl+C` shuts down cleanly.)*

### Terminal 2 — Frontend Control Center (`:5173`)
```powershell
cd frontend
npm run dev
```
Open **`http://127.0.0.1:5173/`**. Vite proxies `/api/*` to ports `8001–8007` and `8014–8020`.

> **Docker Compose Note:** A reference template exists at `logistics_platform/docker-compose.yml`, but containerized execution is **untested** on this Windows development host because Docker is not installed. Use the native Python runner above.

---

## Demo Scenarios (Strictly Separated)

1. **`LIVE_OPERATIONAL` (`broker_backlog`):** From **Live Agentic Workflow**, inject a controlled fault or run against live platform telemetry. In the final audit (`EXP_E1CF4EEB22` / `WF_E3AF8542A4`), 8/8 `qwen2.5:3b` agents ran, Phase 6 executed 3 live read-only queries (`Q_BROKER_QUEUE`, `Q_CONSUMER_LAT`, `Q_TELEMETRY_HEALTH`), Phase 5 returned `AMBIGUOUS_DIAGNOSIS`, Coordinator returned **`ABSTAIN`**, and Phase 9 blocked remediation (`PKG_6920F3B2A1` → `BLOCKED_INELIGIBLE`, `NOT_EXECUTED`).
2. **`EVALUATION_FIXTURE` (`PAIR::consumer_slowdown+schema_corruption`):** Clearly labeled replay fixture (`EXP_R2B_89447C` / `WF_F7AF1580EE` / `PKG_5E18D5C12B`) demonstrating `ACCEPTED_KNOWN_DIAGNOSIS` → `VERIFIED_DIAGNOSIS` → `REHEARSAL_APPROVED` → 3 Pareto-optimal options → `ROLLBACK_VERIFIED_IN_SIMULATION` → SHA-256 Assurance Passport verification → `REQUEST_MODIFICATIONS` → `APPROVE` (`APPROVED_NOT_EXECUTED`, **`NOT_EXECUTED`**).

*(See [`docs/TRACEWISE_3_DEMO_RUNBOOK.md`](docs/TRACEWISE_3_DEMO_RUNBOOK.md) for full walkthrough instructions.)*

---

## Testing & Verification

```bash
# Full backend test suite (Phases 1–9 + Assurance Arena + AST isolation)
pytest tests/phase1 tests/phase2 tests/phase3 tests/phase4 tests/phase5 tests/phase6 tests/phase7 tests/phase8 tests/phase9 -v

# Frontend TypeScript check & production build
cd frontend
npm run build
```

**Verified Baseline:** `87 passed, 0 failed` across `tests/phase1`–`tests/phase9`, and frontend `tsc -b && vite build` (`1591 modules`, `0` errors). See [`docs/TRACEWISE_FINAL_SUBMISSION_READINESS_REPORT.md`](docs/TRACEWISE_FINAL_SUBMISSION_READINESS_REPORT.md) for fresh clean-environment results.

---

## Verified Research Metrics

Recorded in `artifacts/` and [`docs/TRACEWISE_3_FINAL_MASTER_REPORT.md`](docs/TRACEWISE_3_FINAL_MASTER_REPORT.md) using disjoint train (`160`), shrinkage calibration (`80`), conformal calibration (`320`), held-out known (`160`), and unknown-fault (`20`) cohorts:

- **Phase 3 (Twin Fingerprints, `n=160`):** `0.7937` nearest-fingerprint match; `0.8933` single-vs-pair separability (`16` classes, `400` live runs).
- **Phase 4 (Bayesian Diagnosis, `n=160`):** `0.7937` Top-1 (Wilson 95% CI `[0.7245, 0.8492]`), `0.9313` Top-3, `1.0192` log loss, `0.266` Brier, `0.0969` ECE.
- **Phase 5 (Conformal Abstention, `α=0.05`):** Known `14/14` singleton accuracy (`0.9812` marginal coverage, `0.0875` acceptance rate); Unknown `0/20` false accepts (Wilson 95% CI `[0.0, 0.1611]`, `15/20` strict `UNKNOWN_OR_OUT_OF_MODEL`, `5/20` `AMBIGUOUS_DIAGNOSIS` on `triple_fault`) — vs. `100%` unknown false acceptance without abstention.
- **Phase 6 (EIG Investigation, `n=160`):** `1.8125` mean queries (`0.3027` nats/query) vs. `3.85` random (`0.1425`) and `3.8375` fixed-priority (`0.1427`), `0` duplicate observations.
- **Phase 7 (Evidence Verification):** `1.0` detection rate across 60 synthetic mutation tests (tampering, duplicate IDs, invalid provenance).
- **Phase 8 (Counterfactual Rehearsal):** `31/31` controlled offline cases passed.
- **Frozen Model Artifact Integrity:** `artifacts/twin_v2/twin_fingerprint_model_v2.json` SHA-256 = `2309a28c185c182a176edc01f24385c87a1af340680db8f9fd8b15d5edb46915` (byte-preserved via `.gitattributes`).

---

## Known Limitations & Threat Model

- **Small Unknown-Fault Cohort:** `0/20` false accepts (Wilson 95% CI `[0.0, 0.1611]`) demonstrates promising abstention, **not** a universal zero-risk guarantee.
- **Adaptive Conformal Scope:** Passive full-coverage runs preserve finite-sample conformal guarantees (`conformal_guarantee_preserved=True`); adaptive Phase 6 queries set `conformal_guarantee_preserved=False`.
- **Simulation Fidelity:** Both Phase 8 rehearsal and Phase 9 rollback checks run in an isolated steady-state Gaussian CRN twin (`cf-sim-v1.0`), **not** a discrete-event simulator or production staging environment.
- **Assurance Passport Threat Model:** Local SQLite anchoring detects accidental drift, stale-hash submissions (`HTTP 409`), and partial payload edits — it does **not** protect against a full local administrator/root compromise.
- **Localhost Auth Scope:** Without `TW_REMEDIATION_API_TOKEN`, Phase 9 restricts mutations to loopback callers and explicitly records `auth_mode="LOCALHOST_DEMO_SELF_DECLARED"`. Set `TW_REMEDIATION_API_TOKEN` (and `TW_FAULT_CONTROLLER_TOKEN`) before any non-local deployment.
- **Permanent Non-Execution:** `execution_status` is enforced as `NOT_EXECUTED` in Pydantic schemas, SQLite `CHECK` constraints, immutable audit triggers, AST isolation tests, and UI banners.
- **Schema Corruption Target Discrepancy:** Phase 2 `fault_injector/catalogue.py` injects corruption on `producer`, whereas Phase 8 `INTERVENTION_CATALOGUE` targets `schema_validator`. This discrepancy is intentionally preserved and surfaced transparently in approval packages.

---

## Key Documentation

- [`docs/TRACEWISE_3_FINAL_MASTER_REPORT.md`](docs/TRACEWISE_3_FINAL_MASTER_REPORT.md)
- [`docs/TRACEWISE_ROUND_2_FINAL_DEMO_AUDIT.md`](docs/TRACEWISE_ROUND_2_FINAL_DEMO_AUDIT.md)
- [`docs/TRACEWISE_ROUND_2_FINAL_RELEASE_CHECKLIST.md`](docs/TRACEWISE_ROUND_2_FINAL_RELEASE_CHECKLIST.md)
- [`docs/TRACEWISE_3_DEMO_RUNBOOK.md`](docs/TRACEWISE_3_DEMO_RUNBOOK.md)
- [`docs/TRACEWISE_REMEDIATION_ARENA_VALIDATION.md`](docs/TRACEWISE_REMEDIATION_ARENA_VALIDATION.md)
- [`docs/TRACEWISE_GITHUB_INDEPENDENT_AUDIT_REPORT.md`](docs/TRACEWISE_GITHUB_INDEPENDENT_AUDIT_REPORT.md)
- [`docs/KNOWN_LIMITATIONS.md`](docs/KNOWN_LIMITATIONS.md)
