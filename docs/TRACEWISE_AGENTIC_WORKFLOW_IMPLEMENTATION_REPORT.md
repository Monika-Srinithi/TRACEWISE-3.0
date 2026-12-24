# TRACEWISE 3.0 — Agentic Workflow Implementation Report

## 1. Backend Modules Created (`tracewise/agents/`)

- [config.py](file:///d:/Projects/TRACEWISE%203.0/tracewise/agents/config.py): `AgentOrchestratorConfig` (Ollama `http://127.0.0.1:11434`, `qwen2.5:3b`, `45.0s` timeout, SQLite path `data/local_runtime/agent_workflows.db`, Phase 1–8 service URLs).
- [schemas.py](file:///d:/Projects/TRACEWISE%203.0/tracewise/agents/schemas.py): `AgentStatus`, `WorkflowStatus`, `ToolCallRecord`, `AgentMessage`, `AgentExecutionState`, `WorkflowEvent`, `FinalAgentDecision`, `WorkflowRun`, `StartWorkflowRequest`.
- [ollama_client.py](file:///d:/Projects/TRACEWISE%203.0/tracewise/agents/ollama_client.py): Async `invoke_ollama_json()` calling `/api/generate` with `format="json"` and recording actual response & latency.
- [tools.py](file:///d:/Projects/TRACEWISE%203.0/tracewise/agents/tools.py): `call_json_tool()` with full HTTP request/response/timing logging, `snapshot_to_sample()`, and `build_feature_vector_from_samples()`.
- [persistence.py](file:///d:/Projects/TRACEWISE%203.0/tracewise/agents/persistence.py): `WorkflowHistoryStore` persisting `WorkflowRun` JSON snapshots in SQLite.
- [orchestrator.py](file:///d:/Projects/TRACEWISE%203.0/tracewise/agents/orchestrator.py): `AgentOrchestrator` executing the 8 specialist agents in dependency order with SSE event emission and pause/resume/cancel controls.
- [inference_service.py](file:///d:/Projects/TRACEWISE%203.0/tracewise/agents/inference_service.py): FastAPI service on port `8019` (`/agents/health`, `/agents/workflows/start`, `/agents/workflows`, `/agents/workflows/{id}`, `/agents/workflows/{id}/stream`, `/pause`, `/resume`, `/cancel`).

## 2. Frontend Implementation (`frontend/`)

- [AgenticWorkflowView.tsx](file:///d:/Projects/TRACEWISE%203.0/frontend/src/components/AgenticWorkflowView.tsx): Primary landing page (**LIVE AGENTIC WORKFLOW**) featuring:
  - **A. Workflow Canvas:** 8 connected agent nodes with live SSE state transitions (`waiting`, `running`, `completed`, `rejected`, `failed`, `paused`, `cancelled`).
  - **B. Agent Activity Panel:** Actual agent name, current task, model used, tool call table, timestamps, duration, and structured JSON output.
  - **C. Agent Communication Stream:** Real inter-agent messages with sender, receiver, experiment ID, evidence references, and timestamps.
  - **D. Live Execution Timeline:** Real-time SSE event stream (`48` events on a full run).
  - **E. Final Diagnostic Decision:** Authoritative `ACCEPT` / `ABSTAIN` / `REJECT` / `UNSAFE` verdict and deterministic gate summary.
- [App.tsx](file:///d:/Projects/TRACEWISE%203.0/frontend/src/App.tsx) & [vite.config.ts](file:///d:/Projects/TRACEWISE%203.0/frontend/vite.config.ts): Set `LIVE AGENTIC WORKFLOW` as the default primary route while keeping `Monitoring Overview` and all Phase 1–8 pages accessible in the sidebar, and added `/api/agents` proxy to `http://127.0.0.1:8019`.
- **Frontend Build (`npm run build`):** `tsc -b && vite build` passed with `0` errors (`dist/assets/index-DaXWNwYM.js`, `17.56s`).
