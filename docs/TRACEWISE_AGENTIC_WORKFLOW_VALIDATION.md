# TRACEWISE 3.0 — Agentic Workflow Validation Report

**Validation Date:** 2026-12-23  
**Frontend URL:** `http://127.0.0.1:5173/`  
**Agent Orchestrator:** `http://127.0.0.1:8019/agents/health` (`ollama_connected: true`, `["qwen2.5:3b", "llama3.2:3b"]`)

---

## 1. Live Controlled Experiment (`EXP_3FD7E11312` / `WF_183ECE9D75`)

1. **Incident Injection (`broker_backlog`):** Confirmed via modal (`Inject broker_backlog & Run Agents…` → `Confirm & Start Agents`), starting `EXP_3FD7E11312` (`visibility_delay_sec=2.2`).
2. **Cold-Start Observation (Honest Failure Report):** The initial workflow `WF_1497C33844` failed at `Orchestrator Agent` (`llm_response_text: null`) due to the `45s` timeout during Ollama's initial cold model load of `qwen2.5:3b`.
3. **Warm Execution (`WF_183ECE9D75`):** Re-launched `Start Agent Workflow` against active `EXP_3FD7E11312`; all 8 agents executed over SSE (`48` events, `8` inter-agent messages, `0` HTTP 4xx/5xx errors, `0` console errors) and completed in `~62s`:
   - `Orchestrator Agent`: `COMPLETED` (`27913 ms`, `read_fault_experiments` `200`)
   - `Telemetry Analyst Agent`: `COMPLETED` (`9449 ms`, 3× `read_telemetry_snapshot` + 3× `read_broker_metrics` `200`, `broker_pending_count=7`)
   - `Twin Analysis Agent`: `COMPLETED` (`4160 ms`, `evaluate_twin_mahalanobis` `200`, `consumer_slowdown d=4.263351`)
   - `Root Cause Diagnosis Agent`: `REJECTED` (`4207 ms`, `run_bayesian_diagnosis` `200`, Phase 4 `consumer_slowdown 100%`, Phase 5 `AMBIGUOUS_DIAGNOSIS: [broker_backlog, NORMAL, PAIR::broker_backlog+schema_corruption]`)
   - `Investigation Agent`: `COMPLETED` (`8966 ms`, `run_eig_investigation` `200` `0 queries`, `execute_ro_broker_query` `200` `Q_BROKER_QUEUE=8`)
   - `Evidence Auditor Agent`: `REJECTED` (`2887 ms`, `commit_evidence_manifest` `200`, `verify_evidence_gate` `200` `EVIDENCE_PROVENANCE_FAILURE`, `SHA-256=97784683cedf...`)
   - `Counterfactual Safety Agent`: `REJECTED` (`2565 ms`, `rehearse_counterfactual_fix` `200`, `UNSUPPORTED_DIAGNOSIS`)
   - `Decision Coordinator Agent`: `COMPLETED` (`1918 ms`, authoritative verdict **`ABSTAIN`**)
4. **Recovery:** Navigated to `Live Operations` and clicked `Stop & Recover` on `EXP_3FD7E11312` (`status: COMPLETED`, `broker_pending_count: 0`).

---

## 2. Requirements Checklist

| Requirement | Status |
|---|---|
| 1. Real incident detected (`EXP_3FD7E11312`, `broker_pending_count=7..8`) | **PASS** |
| 2. Orchestrator invokes real local Ollama `qwen2.5:3b` agents | **PASS** (note cold-start timeout on `WF_1497C33844`, succeeded on `WF_183ECE9D75`) |
| 3. Agents execute approved read-only tools (`200 OK`) | **PASS** |
| 4. Actual inter-agent messages appear in browser (`8` messages) | **PASS** |
| 5. Shared experiment context (`EXP_3FD7E11312`) preserved | **PASS** |
| 6. Phase 5 abstention remains authoritative (`AMBIGUOUS_DIAGNOSIS`) | **PASS** |
| 7. Phase 7 evidence verification remains authoritative (`EVIDENCE_PROVENANCE_FAILURE`) | **PASS** |
| 8. Phase 8 refuses unsupported intervention (`UNSUPPORTED_DIAGNOSIS`) | **PASS** |
| 9. Real-time SSE events (`48` events) appear in browser | **PASS** |
| 10. Workflow history persisted in SQLite (`agent_workflows.db`) | **PASS** |
