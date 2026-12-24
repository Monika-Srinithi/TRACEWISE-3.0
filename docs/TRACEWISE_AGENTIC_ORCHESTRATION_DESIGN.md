# TRACEWISE 3.0 — Agentic Orchestration Design

## 1. Architecture Overview

`tracewise/agents/` implements a real-time, 8-agent orchestration service running on **`http://127.0.0.1:8019`** (`tracewise.agents.inference_service:create_app`), backed by local Ollama (`http://127.0.0.1:11434`, default `qwen2.5:3b`, fallback `llama3.2:3b`), Server-Sent Events (SSE), and SQLite persistence (`data/local_runtime/agent_workflows.db`).

## 2. Specialist Agents & Dependency DAG

1. **Orchestrator Agent (`orchestrator_agent`)**: Receives incident/experiment ID, inspects active Phase 2 experiments (`GET :8007/experiments`), invokes Ollama for workflow planning, and assigns tasks.
2. **Telemetry Analyst Agent (`telemetry_analyst`)**: Calls `GET :8006/snapshot?refresh=true` and `GET :8002/streams/shipment_events/metrics` (3 samples), identifies anomalies, and reports observations with source references.
3. **Twin Analysis Agent (`twin_analyst`)**: Evaluates the live feature vector against Phase 3 learned fingerprints via Mahalanobis distances and reports closest fit and limitations.
4. **Root Cause Diagnosis Agent (`diagnosis_agent`)**: Calls Phase 4 (`POST :8014/diagnose`) and Phase 5 (`POST :8015/diagnose/verified`). Never treats posterior probability alone as proof; transitions to `REJECTED` if Phase 5 abstains.
5. **Investigation Agent (`investigation_agent`)**: Calls Phase 6 (`POST :8016/investigation/run` and `POST :8016/investigation/execute` `Q_BROKER_QUEUE`), explaining why adaptive queries were or were not selected.
6. **Evidence Auditor Agent (`evidence_auditor`)**: Commits `EVD_<ID>_01` and verifies via Phase 7 (`POST :8017/evidence/commit`, `POST :8017/evidence/verify`). Cannot override failed verification.
7. **Counterfactual Safety Agent (`counterfactual_safety`)**: Evaluates eligible, verified diagnoses via Phase 8 (`POST :8018/counterfactual/rehearse`). Never executes live production remediation.
8. **Decision Coordinator Agent (`decision_coordinator`)**: Synthesizes the final verdict (`ACCEPT`, `ABSTAIN`, `REJECT`, or `UNSAFE`) **strictly from the deterministic Phase 5, Phase 7, and Phase 8 gates**.

## 3. Safety & Continuity Controls

- **Isolated `WorkflowContext`:** Each `workflow_id` is bound to a single `experiment_id`, `data_source` (`LIVE_OPERATIONAL` vs `EVALUATION_FIXTURE`), pause/resume `asyncio.Event`, cancellation flag, and dedicated SSE subscriber queues.
- **Read-Only Default:** All operational tools are `GET` or read-only investigation calls; fault injection requires explicit UI confirmation.
- **Deterministic Gate Authority:** The LLM (`qwen2.5:3b`) generates structured JSON summaries grounded in tool outputs and cannot override Phase 5, 7, or 8 rejections.
