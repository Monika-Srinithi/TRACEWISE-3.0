# TRACEWISE 3.0

**Calibrated Differential Reenactment for Evidence-Verified Root-Cause Diagnosis & Counterfactual Fix Rehearsal**

TRACEWISE 3.0 is an autonomous, safety-gated root-cause diagnosis (RCA) and remediation-rehearsal platform for distributed data pipelines. Instead of relying on closed-world classifiers or ungrounded LLM explanations, it combines a live multi-service logistics platform, learned operational twin fingerprints, covariance-aware Bayesian inference, finite-sample conformal abstention, expected information gain (EIG) active investigation, cryptographic evidence verification, isolated counterfactual rehearsal, and an 8-agent Ollama-backed orchestration UI.

> **Core Decision Principle:** A root cause is accepted only when it has verified evidence provenance and SHA-256 integrity, passes finite-sample conformal compatibility against learned twin distributions (abstaining on ambiguous or out-of-model faults), and—before any intervention is endorsed—demonstrates statistically significant improvement without hard safety violations in isolated counterfactual rehearsal.

---

## Architecture Overview

```mermaid
flowchart LR
    subgraph Platform["Live Logistics Platform (Phases 1-2)"]
        P["Producer API :8001"] --> B["Event Broker :8002"]
        B --> C["Consumer :8003"]
        C --> V["Schema Validator :8004"]
        C --> O["Processor :8005"]
        P & B & C & V & O --> T["Telemetry Aggregator :8006"]
    end

    FI["Fault Injector :8007 (Isolated)"] -.->|"Injects 5 Single + 10 Pair Faults"| Platform
    FI --> GT[("ground_truth.db (Hidden)")]

    subgraph Core["TRACEWISE Diagnostic & Verification Core (Phases 3-8)"]
        TW["Twin Fingerprints (Phase 3)"] --> BD["Bayesian Diagnosis :8014 (Phase 4)"]
        BD --> CF["Conformal Abstention :8015 (Phase 5)"]
        CF -->|"Ambiguous"| IG["EIG Investigation :8016 (Phase 6)"]
        IG -->|"Read-Only Connectors"| T
        IG --> EV["Evidence & Necessity Gate :8017 (Phase 7)"]
        CF -->|"Singleton"| EV
        EV --> CR["Counterfactual Rehearsal :8018 (Phase 8)"]
    end

    AG["8-Agent Orchestrator :8019 (Ollama + SSE)"] <--> Core
    UI["React/TypeScript Control Center :5173"] <--> AG & Platform & Core
```

---

## Implemented Modules & Capabilities

| Phase | Directory | Responsibility | Service / Port |
|---|---|---|---|
| **Phase 1** | `logistics_platform/` | 6 FastAPI microservices with SQLite stream persistence and `traceparent` correlation | `:8001`–`:8006` |
| **Phase 2** | `fault_injector/` | Deterministic controller for 5 single + 10 pair faults with isolated `ground_truth.db` | `:8007` |
| **Phase 3** | `tracewise/twin/` | 10-feature (`twin-feat-v1.0`) shrinkage-covariance Gaussian twin models (`twin-fp-v2-calibrated`) | Offline / Library |
| **Phase 4** | `tracewise/diagnosis/` | Log-space covariance-aware Bayesian posterior over 16 hypotheses (`NORMAL` + 5 single + 10 pair) | `:8014` |
| **Phase 5** | `tracewise/abstention/` | Class-conditional Mahalanobis conformal gate & unknown-fault detection | `:8015` |
| **Phase 6** | `tracewise/investigation/` | 15-bin Gaussian CDF Expected Information Gain (EIG) planner with 8 read-only connectors | `:8016` |
| **Phase 7** | `tracewise/evidence_verification/` | `canon-v1.0` canonicalization, SHA-256 hash-chain manifests, provenance & leave-one-out necessity gate | `:8017` |
| **Phase 8** | `tracewise/counterfactual/` | Isolated Common Random Numbers (CRN) twin rehearsal (`cf-sim-v1.0`) with normal-envelope safety bounds | `:8018` |
| **Agents** | `tracewise/agents/` | 8-agent real-time orchestrator (`qwen2.5:3b` / `llama3.2:3b` via Ollama), SSE streaming, pause/resume/cancel | `:8019` |
| **UI** | `frontend/` | React 18 + TypeScript + Vite control center (`AgenticWorkflowView` + Phase 1–8 views) | `:5173` |

### Agentic Workflow (`tracewise/agents/`)

The `AgentOrchestrator` (`agents-v1.0`) coordinates 8 specialist agents in dependency order with real HTTP tool execution, SQLite run persistence (`data/local_runtime/agent_workflows.db`), and live SSE event streaming:

1. `orchestrator_agent` — Workflow & experiment coordinator
2. `telemetry_analyst` — Live operational telemetry & anomaly analyst
3. `twin_analyst` — Phase 3 learned twin fingerprint interpreter
4. `diagnosis_agent` — Phase 4 Bayesian & Phase 5 conformal analyst
5. `investigation_agent` — Phase 6 EIG & read-only query specialist
6. `evidence_auditor` — Phase 7 provenance, SHA-256 & necessity auditor
7. `counterfactual_safety` — Phase 8 isolated twin fix rehearsal specialist
8. `decision_coordinator` — Authoritative gate summarizer (`ACCEPT`, `ABSTAIN`, `REJECT`, `UNSAFE`)

---

## Repository Structure

```text
TRACEWISE 3.0/
├── artifacts/               # Saved models, conformal calibration, and phase evaluation JSON reports
├── data/                    # Datasets, evaluation cohorts, and local runtime SQLite stores
├── docs/                    # Architecture specs, audits, protocols, demo runbook, and reports
├── fault_injector/          # Phase 2 isolated fault-injection FastAPI service & ground truth store
├── frontend/                # React + TypeScript + Vite control center (tracewise-control-center)
├── logistics_platform/      # Phase 1 6-service FastAPI logistics platform & docker-compose.yml
├── scripts/                 # Local multi-process platform runner & Phase 3–8 evaluation scripts
├── tests/                   # Phase 1–8 unit, integration, statistical, and isolation test suites
├── tracewise/               # Core diagnostic, verification, counterfactual, and agentic modules
│   ├── twin/
│   ├── diagnosis/
│   ├── abstention/
│   ├── investigation/
│   ├── evidence_verification/
│   ├── counterfactual/
│   └── agents/
└── pyproject.toml
```

---

## Prerequisites

- **Python** `>= 3.11` (developed on Python 3.11.9) with `fastapi`, `uvicorn`, `pydantic`, `numpy`, `scipy`, `sqlalchemy`, `httpx`, and `pytest` / `pytest-asyncio`
- **Node.js & npm** (for `frontend/`)
- **Ollama** running locally on `http://127.0.0.1:11434` with `qwen2.5:3b` (default) or `llama3.2:3b` (fallback) for the 8-agent workflow

---

## Quick Start (Local Multi-Process Stack)

Set `PYTHONPATH=.` from the repository root when running Python services.

### 1. Start the Live Logistics Platform (Ports `8001`–`8006`)

```bash
python -m scripts.run_local_platform --data-dir data/demo_platform
```

### 2. Start the Fault Injector & Cognitive/Agent Services

In separate terminals (from the repository root):

```bash
# Phase 2: Fault Injection Controller (Port 8007)
python -m uvicorn fault_injector.app:create_app --factory --host 127.0.0.1 --port 8007

# Phase 4: Bayesian Diagnosis (Port 8014)
python -m uvicorn tracewise.diagnosis.inference_service:create_app --factory --host 127.0.0.1 --port 8014

# Phase 5: Conformal Abstention (Port 8015)
python -m uvicorn tracewise.abstention.inference_service:create_app --factory --host 127.0.0.1 --port 8015

# Phase 6: EIG Investigation Planner (Port 8016)
python -m uvicorn tracewise.investigation.inference_service:create_app --factory --host 127.0.0.1 --port 8016

# Phase 7: Evidence Verification Gate (Port 8017)
python -m uvicorn tracewise.evidence_verification.inference_service:create_app --factory --host 127.0.0.1 --port 8017

# Phase 8: Counterfactual Rehearsal (Port 8018)
python -m uvicorn tracewise.counterfactual.inference_service:create_counterfactual_app --factory --host 127.0.0.1 --port 8018

# Agentic Orchestrator (Port 8019, requires Ollama on :11434)
python -m uvicorn tracewise.agents.inference_service:create_app --factory --host 127.0.0.1 --port 8019
```

### 3. Start the Frontend Control Center (Port `5173`)

```bash
cd frontend
npm install
npm run dev
```

Open `http://127.0.0.1:5173`. Vite proxies `/api/*` endpoints directly to ports `8001`–`8007` and `8014`–`8019`.

*(A Docker Compose definition for the operational stack is also available at `logistics_platform/docker-compose.yml`.)*

---

## Testing & Evaluation

### Run the Phase 1–8 Test Suite

```bash
pytest tests/phase1 tests/phase2 tests/phase3 tests/phase4 tests/phase5 tests/phase6 tests/phase7 tests/phase8 -v
```

### Run Offline Phase Evaluation Pipelines

```bash
python -m scripts.run_phase3_validation_upgrade
python -m scripts.run_phase4_evaluation
python -m scripts.run_phase5_pipeline
python -m scripts.run_phase6_evaluation
python -m scripts.run_phase7_evaluation
python -m scripts.run_phase8_evaluation
```

### Frontend Production Build Check

```bash
cd frontend
npm run build
```

---

## Observed Benchmark Results

All metrics below are recorded in `artifacts/` and documented in `docs/TRACEWISE_3_FINAL_MASTER_REPORT.md` using disjoint train (`160`), shrinkage calibration (`80`), conformal calibration (`320`), held-out known (`160`), and unknown-fault (`20`) runs:

- **Phase 3 (Twin Fingerprints, $n=160$):** `0.7937` nearest-match rate; `0.8933` single-vs-pair mode separability.
- **Phase 4 (Bayesian Diagnosis, $n=160$):** Covariance-aware Gaussian achieves `0.7937` Top-1 accuracy, `0.9313` Top-3 accuracy, `1.0192` log loss, `0.266` Brier score, and `0.0969` ECE (outperforming the marginal independent baseline across log loss `1.0761`, Brier `0.2763`, and ECE `0.1119`).
- **Phase 5 (Conformal Abstention, $\alpha=0.05$):**
  - Known cohort ($n=160$): `1.0` accepted accuracy (`14/14` singletons), `0.0` selective risk, `0.9812` empirical marginal coverage, `0.0875` singleton acceptance rate.
  - Unknown cohort ($n=20$): `1.0` total unknown abstention (`0.0` unknown false acceptance vs. `1.0` in Phase 4 without abstention) and `0.75` strict `UNKNOWN_OR_OUT_OF_MODEL` detection.
- **Phase 6 (EIG Investigation, $n=160$):** `1.8125` mean queries (`0.3027` nats/query) vs. `3.85` random (`0.1425` nats/query) and `3.8375` fixed-priority (`0.1427` nats/query), with `0` duplicate/overlapping observations.
- **Phase 7 (Evidence Verification):** `1.0` detection rate across 60 synthetic mutation cases (tampering, duplicate IDs, invalid provenance) and `0.0` unknown false acceptance.
- **Phase 8 (Counterfactual Rehearsal):** `31/31` controlled rehearsal cases passed across 16 underlying fault scenarios (approving valid single/pair interventions while rejecting no-ops, wrong targets, tampered manifests, out-of-bounds parameters, and unsafe side effects).
- **Regression Suite:** `62 passed, 0 failed` across `tests/phase1`–`tests/phase8`.

---

## Known Limitations & Scope

- **Adaptive Conformal Scope:** Finite-sample conformal coverage (`conformal_guarantee_preserved=True`) applies to passive full-coverage evaluation; once Phase 6 executes adaptive queries (`queries_executed > 0`), `conformal_guarantee_preserved` is explicitly set to `False`.
- **Evidence Anchoring:** Phase 7 SHA-256 hash chains are stored in local SQLite (`evidence_registry.db`) rather than an external KMS/ledger, and `canon-v1.0` rounds floats to 8 decimal places.
- **Counterfactual Simulation Fidelity:** Phase 8 `CounterfactualTwinRuntime` simulates interventions in the learned multivariate Gaussian twin space using CRN rather than discrete-event queueing; `REHEARSAL_APPROVED` never authorizes automatic production remediation.
- **Future Work:** Adversarial prompt-injection hardening (Phase 9) and Baselines A–F benchmarking / containerized Docker Compose verification (Phase 10).

---

## Documentation

Detailed design specifications, audit reports, and demo procedures are located in [`docs/`](docs/):

- [`docs/SYSTEM_ARCHITECTURE.md`](docs/SYSTEM_ARCHITECTURE.md)
- [`docs/TRACEWISE_3_TECHNICAL_SUMMARY.md`](docs/TRACEWISE_3_TECHNICAL_SUMMARY.md)
- [`docs/TRACEWISE_3_FINAL_MASTER_REPORT.md`](docs/TRACEWISE_3_FINAL_MASTER_REPORT.md)
- [`docs/TRACEWISE_3_DEMO_RUNBOOK.md`](docs/TRACEWISE_3_DEMO_RUNBOOK.md)
- [`docs/KNOWN_LIMITATIONS.md`](docs/KNOWN_LIMITATIONS.md)
