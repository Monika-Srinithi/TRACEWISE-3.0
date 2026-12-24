# TRACEWISE 3.0 – System Architecture

## 1. Architectural Overview

TRACEWISE 3.0 is an autonomous, evidence-driven root-cause diagnosis framework built around **Calibrated Differential Reenactment**. It strictly separates:
1. **The Monitored Operational Platform** (live logistics microservices generating real events, metrics, logs, and traces).
2. **The Fault Injection Controller** (isolated service injecting controlled faults and recording ground truth independently).
3. **The TRACEWISE 3.0 Diagnostic Core** (read-only connectors, deterministic inference/twin/verification engines, and controlled LLM/LangGraph orchestration).
4. **The Investigation Dashboard** (React + TypeScript + Recharts UI).

```mermaid
flowchart LR
    subgraph Platform["Live Logistics Data Platform (Read-Only Target)"]
        P["Shipment Producer API"] --> B["Event Broker (Streams)"]
        B --> C["Shipment Consumer"]
        C --> V["Schema Validation Service"]
        C --> O["Operational Processing"]
        O --> DB[("Operational DB")]
        P & B & C & V & O & DB --> TEL["Telemetry Collector (Metrics/Logs/Traces)"]
    end

    FI["Fault Injection Controller (Isolated)"] -.->|"Injects Faults"| Platform
    FI --> GT[("Ground Truth Store (Hidden from TRACEWISE)")]

    subgraph Tracewise["TRACEWISE 3.0 Diagnostic Engine"]
        RO["Read-Only Connectors (GET / SELECT-only)"]
        IG["Information-Gain Planner"]
        BD["Bayesian Diagnosis Engine"]
        TW["Isolated Digital Twin & Fingerprints"]
        CF["Conformal Abstention Gate"]
        EV["Evidence-ID & Hash Gate"]
        NEC["Necessity & Fix Rehearsal"]
        AG["LangGraph Agent Orchestrator (Ollama)"]
    end

    TEL -->|"Read-Only"| RO
    DB -->|"SELECT-only"| RO
    RO --> IG --> BD --> TW --> CF --> EV --> NEC
    AG <--> IG & EV
```

---

## 2. Repository Layout (Target)

```text
TRACEWISE 3.0/
├── docs/                           # Architecture, audit, methodology, and phase reports
├── platform/                       # Phase 1: Live operational microservices
│   ├── common/                     # Shared schemas, OTel/telemetry helpers, config
│   ├── producer_api/               # Shipment Producer FastAPI service
│   ├── broker/                     # Event queue / stream broker service
│   ├── consumer/                   # Shipment Consumer service
│   ├── schema_validator/           # Schema Validation service
│   ├── processor/                  # Operational Processing service
│   ├── telemetry/                  # Metrics, logs, traces aggregator
│   └── docker-compose.yml          # Containerized stack definition
├── fault_injector/                 # Phase 2: Isolated fault injection & ground-truth store
├── tracewise/                      # Phases 3–9: Diagnostic core
│   ├── twin/                       # Digital twin simulator & fingerprint learner
│   ├── diagnosis/                  # Bayesian inference, conformal abstention, EIG planner
│   ├── verification/               # Evidence-ID gate, hash commitments, necessity, fix rehearsal
│   ├── security/                   # Read-only DB/HTTP enforcement, SQL parser, audit logger
│   ├── agents/                     # LangGraph orchestration & Ollama structured-JSON agents
│   └── api/                        # Diagnostic backend API for dashboard
├── benchmarks/                     # Phase 10: Reproducible benchmarks (Baselines A–F)
├── dashboard/                      # React + TypeScript + Recharts UI
├── scripts/                        # Local multi-process launcher & demo runners
└── tests/                          # Unit, integration, statistical, and security test suites
```

---

## 3. Core Design Principles

1. **Deterministic Math vs. LLM Reasoning:**
   - Deterministic Python (`numpy`, `scipy`, `pydantic`, `sqlite3`/`sqlalchemy`): signal extraction, label discretization, twin fingerprint learning, log-space Bayesian posterior updates, conformal nonconformity scoring, expected information gain (EIG), SHA-256 hash commitments, SQL AST/regex read-only validation, Evidence-ID verification.
   - Local LLM via Ollama (`qwen2.5:3b` / `llama3.2:3b` with structured JSON): hypothesis explanation, investigation narrative, human-readable causal report generation.
2. **Strict Read-Only Boundary:**
   - TRACEWISE connectors only have read-only database credentials/transactions (`PRAGMA query_only = ON` / `READ ONLY` transaction) and `GET`-only HTTP clients.
   - Every tool call passes through a deterministic security gate that rejects mutations and writes an immutable audit log entry.
3. **Dual-Gate Acceptance Policy:**
   - A diagnosis $H^*$ is accepted **only if**:
     1. Posterior dominance: $P(H^* \mid O) \ge \tau_{\text{post}}$ (baseline `0.80`), AND
     2. Statistical twin consistency: conformal fit p-value $p(H^*, O) \ge \alpha_{\text{cal}}$ (calibrated on held-out data to control wrong-confident rate), AND
     3. Evidence-ID verification gate passes with zero ungrounded claims.
   - Otherwise, return `INCONCLUSIVE – INSUFFICIENT OR INCONSISTENT EVIDENCE`.
