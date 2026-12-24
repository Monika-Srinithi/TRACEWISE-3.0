# TRACEWISE 3.0 — Final Independent Agentic Execution Audit

**Audit Date:** 2026-12-23  
**Audited Service:** `tracewise/agents/` (`http://127.0.0.1:8019`) & `frontend/src/components/AgenticWorkflowView.tsx` (`http://127.0.0.1:5173`)  
**Persistence Inspected:** `data/local_runtime/agent_workflows.db`  
**Strict Constraints:** No trained models, calibration cohorts, or evaluation datasets were modified.

---

## 1. Classification Summary

### A. Independently Verified Capabilities (`PASS`)
1. **Genuine Ollama Inference Across All 8 Agents (`WF_183ECE9D75` / `EXP_3FD7E11312`):**
   - Inspected directly in SQLite `agent_workflows.db`: all 8 agents invoked `qwen2.5:3b` via `http://127.0.0.1:11434/api/generate` (`llm_response_text` populated for all 8/8 agents).
   - Recorded per-agent status & duration:
     - `orchestrator_agent`: `completed` (`27913.46 ms`, `1` tool call)
     - `telemetry_analyst`: `completed` (`9448.88 ms`, `6` tool calls)
     - `twin_analyst`: `completed` (`4160.39 ms`, `1` tool call)
     - `diagnosis_agent`: `rejected` (`4206.58 ms`, `1` tool call)
     - `investigation_agent`: `completed` (`8966.42 ms`, `2` tool calls)
     - `evidence_auditor`: `rejected` (`2886.98 ms`, `2` tool calls)
     - `counterfactual_safety`: `rejected` (`2564.80 ms`, `1` tool call)
     - `decision_coordinator`: `completed` (`1917.83 ms`, `0` tool calls)
2. **Real Tool Execution Against Live Backend Endpoints:**
   - All 14 HTTP tool calls in `WF_183ECE9D75` hit real endpoints (`:8007/experiments`, `:8006/snapshot`, `:8002/streams/shipment_events/metrics`, `:8014/diagnose`, `:8015/diagnose/verified`, `:8016/investigation/run`, `:8016/investigation/execute` `Q_BROKER_QUEUE=8`, `:8017/evidence/commit`, `:8017/evidence/verify`, `:8018/counterfactual/rehearse`) with `200 OK`.
3. **Shared Workflow & Experiment Context + SSE Persistence:**
   - `WF_183ECE9D75` persisted `48` SSE `WorkflowEvent`s and `8` `AgentMessage`s all bound to `EXP_3FD7E11312`.
4. **Pause, Resume & Cancellation:**
   - `WF_0C0C4DE122`: `POST /pause` → `"paused"`, `POST /resume` → `"running"`, `POST /cancel` → `"cancelled"`.
   - `WF_1138F306ED`: completed end-to-end (`"completed"`) after pause/resume.
   - `WF_7424D21B72`: `POST /cancel` → `"cancelled"`.
5. **Concurrent Workflow Context & Evidence Isolation:**
   - Simultaneous `WF_84C07B0FB8` (`LIVE_OPERATIONAL`, `EXP_AUDIT_CONC_A`) and `WF_4A65AE5775` (`EVALUATION_FIXTURE`, `EXP_AUDIT_CONC_B`) both completed with zero cross-contamination (`wf_a_msg_exps == ["EXP_AUDIT_CONC_A"]`, `wf_b_msg_exps == ["EXP_AUDIT_CONC_B"]`, `wf_b_conformal == "ACCEPTED_KNOWN_DIAGNOSIS"`).
6. **Deterministic Gate Authority:**
   - `decision_coordinator` computes `verdict` (`ACCEPT` / `ABSTAIN` / `REJECT` / `UNSAFE`) strictly from Phase 5, 7, and 8 outcomes (`orchestrator.py`); `WF_183ECE9D75` returned **`ABSTAIN`**.
7. **Build & Regression Verification:**
   - `cd frontend; npm run build`: `0` errors (`3.19s`).
   - `pytest tests/phase6 tests/phase7 tests/phase8 -v`: **32 passed, 0 failed, 1 warning** (`199.97s`).

### B. Partial Capabilities (`PASS WITH LIMITATIONS`)
1. **Inter-Agent Message Generation:**
   - Messages in `_post_message()` (`orchestrator.py`) are deterministic Python f-strings populated with **actual live runtime agent outputs** (`anomalies`, `closest['hypothesis_id']`, `dec_status`, `ro_obs['value']`, `verdict`), rather than static dummy strings or free-form LLM-generated text.
2. **Synchronous SQLite Persistence Under Load:**
   - `WorkflowHistoryStore.save_run()` executes synchronous `sqlite3.connect` inside `_emit()`, which can briefly delay `GET /agents/workflows/{id}` responses when multiple concurrent workflows and Ollama calls run simultaneously (observed `ReadTimeout` at `5s` in `task-1483`, resolved at `20s`).

### C. Failures & Remaining Defects (`FAIL` — Preserved Honestly)
1. **Ollama Cold-Start Timeout (`WF_1497C33844`):**
   - When `qwen2.5:3b` is not yet loaded in memory, the first `invoke_ollama_json` call can exceed `ollama_timeout_sec = 45.0`, causing `Orchestrator Agent` to fail with `llm_response_text: null`. Subsequent warm runs (`WF_183ECE9D75`, `WF_84C07B0FB8`, `WF_4A65AE5775`) succeed reliably.
2. **Phase 7 `EVIDENCE_PROVENANCE_FAILURE` (`UNVERIFIABLE_SOURCE`):**
   - Inspected `WF_183ECE9D75` `provenance_validation` in SQLite:
     `{"evidence_id": "EVD_EXP_3FD7E11312_01", "status": "UNVERIFIABLE_SOURCE", "reason": "Unapproved connector source_id 'broker-01'"}`.
   - Root cause: `orchestrator.py` passed `"source_id": "broker-01"` instead of `ro_obs.get("source_id")` (`"http://127.0.0.1:8002/streams/shipment_events/metrics"`), which fails `provenance_verifier.py` lines 71–77 (`valid_prefixes = ("http://", "https://", "replay://broker/", "sqlite_ro://broker")`).
   - Minimal 1-line fix (documented, not applied during audit): pass `(ro_obs or {}).get("source_id") or f"{urls['broker']}/streams/shipment_events/metrics"`.

---

## 2. Final Audit Verdict

**PASS WITH LIMITATIONS** — All 8 agents genuinely invoke local Ollama (`qwen2.5:3b`), call real Phase 1–8 HTTP tools, stream real SSE events, isolate concurrent contexts, support pause/resume/cancel, and obey deterministic safety gates, with the cold-start `45s` timeout and `source_id: "broker-01"` provenance mismatch documented above.
