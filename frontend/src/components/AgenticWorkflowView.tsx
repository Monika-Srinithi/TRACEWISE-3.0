import React, { useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import type { AgentExecutionState, TelemetrySample, WorkflowRun } from "../types/tracewise";

interface AgenticWorkflowViewProps {
  activeExperiments: any[];
  controllerToken: string;
  knownFixtureSamples: TelemetrySample[];
  onRefreshFaults: () => Promise<void>;
}

const AGENT_ORDER = [
  "orchestrator_agent",
  "telemetry_analyst",
  "twin_analyst",
  "diagnosis_agent",
  "investigation_agent",
  "evidence_auditor",
  "counterfactual_safety",
  "decision_coordinator",
];

const statusStyle = (status: string) => {
  if (status === "completed") return { bg: "linear-gradient(180deg, #FBF8F2 0%, #EDE6D7 100%)", border: "#16284C", badge: "badge-ok", ring: "none" };
  if (status === "running") return { bg: "linear-gradient(180deg, #FBF8F2 0%, #FBEBD0 100%)", border: "#FFB547", badge: "badge-info", ring: "0 0 0 3px rgba(255, 181, 71, 0.38)" };
  if (status === "rejected") return { bg: "linear-gradient(180deg, #FBF8F2 0%, #FFE4BD 100%)", border: "#C47F0F", badge: "badge-warn", ring: "none" };
  if (status === "failed") return { bg: "linear-gradient(180deg, #16284C 0%, #0C1830 100%)", border: "#FFB547", badge: "badge-err", ring: "none" };
  if (status === "paused") return { bg: "linear-gradient(180deg, #FBF8F2 0%, #D8DFE9 100%)", border: "#29447A", badge: "badge-purple", ring: "none" };
  if (status === "cancelled") return { bg: "#EDE6D7", border: "#8E9EB9", badge: "badge-neutral", ring: "none" };
  return { bg: "#FBF8F2", border: "#CFC4AD", badge: "badge-neutral", ring: "none" };
};

export const AgenticWorkflowView: React.FC<AgenticWorkflowViewProps> = ({
  activeExperiments,
  controllerToken,
  knownFixtureSamples,
  onRefreshFaults,
}) => {
  const [health, setHealth] = useState<any>(null);
  const [modelName, setModelName] = useState("qwen2.5:3b");
  const [dataSource, setDataSource] = useState<"LIVE_OPERATIONAL" | "EVALUATION_FIXTURE">("LIVE_OPERATIONAL");
  const [workflow, setWorkflow] = useState<WorkflowRun | null>(null);
  const [history, setHistory] = useState<WorkflowRun[]>([]);
  const [selectedAgentId, setSelectedAgentId] = useState<string>("orchestrator_agent");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [confirmFaultOpen, setConfirmFaultOpen] = useState(false);
  const sseRef = useRef<EventSource | null>(null);

  const loadMeta = async () => {
    try {
      const [h, list] = await Promise.all([
        api.getAgentsHealth().catch(() => null),
        api.listAgentWorkflows(15).catch(() => []),
      ]);
      if (h) {
        setHealth(h);
        if (h.default_model) setModelName(h.default_model);
      }
      setHistory(list);
      if (!workflow && list.length > 0) {
        setWorkflow(list[0]);
      }
    } catch {
      // handled gracefully
    }
  };

  useEffect(() => {
    loadMeta();
    return () => {
      if (sseRef.current) sseRef.current.close();
    };
  }, []);

  const attachSse = (wfId: string) => {
    if (sseRef.current) {
      sseRef.current.close();
    }
    const es = new EventSource(`/api/agents/workflows/${wfId}/stream`);
    sseRef.current = es;
    es.onmessage = (ev) => {
      try {
        const data = JSON.parse(ev.data);
        if (data.workflow) {
          setWorkflow(data.workflow);
          const running = Object.values(data.workflow.agents || {}).find(
            (a: any) => a.status === "running"
          ) as AgentExecutionState | undefined;
          if (running) setSelectedAgentId(running.agent_id);
          if (["completed", "failed", "cancelled"].includes(data.workflow.status)) {
            es.close();
            api.listAgentWorkflows(15).then(setHistory).catch(() => {});
          }
        }
      } catch {
        // ignore keepalive parse
      }
    };
    es.onerror = () => {
      es.close();
    };
  };

  const handleStartWorkflow = async () => {
    setBusy(true);
    setError(null);
    try {
      const runningExp = activeExperiments.find((e) => e.status === "RUNNING");
      const reqBody: any = {
        data_source: dataSource,
        model_name: modelName,
        controller_token: controllerToken,
      };
      if (dataSource === "LIVE_OPERATIONAL" && runningExp) {
        reqBody.experiment_id = runningExp.experiment_id;
      }
      if (dataSource === "EVALUATION_FIXTURE") {
        reqBody.experiment_id = `EXP_FIX_${Date.now().toString(36).toUpperCase()}`;
        reqBody.fixture_samples = knownFixtureSamples;
      }
      const started = await api.startAgentWorkflow(reqBody);
      setWorkflow(started);
      setSelectedAgentId("orchestrator_agent");
      attachSse(started.workflow_id);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  const handleInjectBrokerBacklog = async () => {
    setConfirmFaultOpen(false);
    setBusy(true);
    setError(null);
    try {
      const created = await api.createExperiment(controllerToken, {
        faults: [{ fault_type: "broker_backlog", parameters: { visibility_delay_sec: 2.2 } }],
        seed: Math.floor(9000 + (Date.now() % 900)),
      });
      await api.startExperiment(controllerToken, created.experiment_id);
      await onRefreshFaults();
      setTimeout(async () => {
        const started = await api.startAgentWorkflow({
          experiment_id: created.experiment_id,
          data_source: "LIVE_OPERATIONAL",
          model_name: modelName,
          controller_token: controllerToken,
        });
        setWorkflow(started);
        setSelectedAgentId("orchestrator_agent");
        attachSse(started.workflow_id);
        setBusy(false);
      }, 2200);
    } catch (e: any) {
      setError(e.message);
      setBusy(false);
    }
  };

  const handleControl = async (action: "pause" | "resume" | "cancel") => {
    if (!workflow) return;
    try {
      const updated =
        action === "pause"
          ? await api.pauseAgentWorkflow(workflow.workflow_id)
          : action === "resume"
          ? await api.resumeAgentWorkflow(workflow.workflow_id)
          : await api.cancelAgentWorkflow(workflow.workflow_id);
      setWorkflow(updated);
    } catch (e: any) {
      setError(e.message);
    }
  };

  const selectedAgent: AgentExecutionState | null =
    workflow?.agents?.[selectedAgentId] || null;

  const runningExp = activeExperiments.find((e) => e.status === "RUNNING");

  return (
    <div className="grid" style={{ gap: 16 }}>
      {/* Orchestration Control Header */}
      <div className="card card-hero">
        <div className="card-header" style={{ marginBottom: 0 }}>
          <div>
            <div className="section-eyebrow" style={{ color: "var(--amber-500)" }}>
              Multi-Agent Control Plane · Port 8019
            </div>
            <h3 className="card-title" style={{ fontSize: 16 }}>
              LIVE AGENTIC WORKFLOW — 8-Agent Ollama &amp; Tool Orchestration
            </h3>
            <div className="kpi-sub" style={{ marginTop: 6 }}>
              Ollama:{" "}
              <span className={`badge ${health?.ollama_connected ? "badge-ok" : "badge-err"}`}>
                {health?.ollama_connected ? `CONNECTED (${(health.installed_models || []).join(", ")})` : "OFFLINE"}
              </span>{" "}
              · Active Fault: <code className="mono">{runningExp ? `${runningExp.experiment_id} (RUNNING)` : "None (Normal Baseline)"}</code>
              {workflow && (
                <>
                  {" "}
                  · Workflow: <code className="mono">{workflow.workflow_id}</code> · Exp:{" "}
                  <code className="mono">{workflow.experiment_id}</code> (
                  <strong>{workflow.data_source}</strong>)
                </>
              )}
            </div>
          </div>
          <span className={`badge ${statusStyle(workflow?.status || "waiting").badge}`}>
            {(workflow?.status || "IDLE").toUpperCase()}
          </span>
        </div>

        <div className="toolbar-row">
          <div className="field-group">
            <span className="field-label">Model</span>
            <select
              className="select"
              value={modelName}
              onChange={(e) => setModelName(e.target.value)}
            >
              {(health?.installed_models?.length ? health.installed_models : ["qwen2.5:3b", "llama3.2:3b"]).map(
                (m: string) => (
                  <option key={m} value={m}>{m}</option>
                )
              )}
            </select>
          </div>
          <div className="field-group">
            <span className="field-label">Data Source</span>
            <select
              className="select"
              value={dataSource}
              onChange={(e) => setDataSource(e.target.value as any)}
            >
              <option value="LIVE_OPERATIONAL">LIVE_OPERATIONAL</option>
              <option value="EVALUATION_FIXTURE">EVALUATION_FIXTURE (Known Pair)</option>
            </select>
          </div>
          <div className="field-group" style={{ flex: "1 1 240px", maxWidth: 340 }}>
            <span className="field-label">Execution History ({history.length})</span>
            <select
              className="select"
              value={workflow?.workflow_id || ""}
              onChange={async (e) => {
                if (!e.target.value) return;
                const loaded = await api.getAgentWorkflow(e.target.value);
                setWorkflow(loaded);
              }}
            >
              <option value="">Select past workflow…</option>
              {history.map((h) => (
                <option key={h.workflow_id} value={h.workflow_id}>
                  {h.workflow_id} · {h.experiment_id} ({h.status})
                </option>
              ))}
            </select>
          </div>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginLeft: "auto" }}>
            <button className="btn btn-primary" disabled={busy} onClick={handleStartWorkflow}>
              {busy ? "Launching…" : "Start Agent Workflow"}
            </button>
            <button className="btn btn-danger" disabled={busy} onClick={() => setConfirmFaultOpen(true)}>
              Inject broker_backlog &amp; Run
            </button>
            {workflow?.status === "running" && (
              <button className="btn" onClick={() => handleControl("pause")}>Pause</button>
            )}
            {workflow?.status === "paused" && (
              <button className="btn btn-primary" onClick={() => handleControl("resume")}>Resume</button>
            )}
            {(workflow?.status === "running" || workflow?.status === "paused") && (
              <button className="btn btn-danger" onClick={() => handleControl("cancel")}>Cancel</button>
            )}
          </div>
        </div>
        {error && <div className="alert alert-err" style={{ marginTop: 12, marginBottom: 0 }}>{error}</div>}
      </div>

      {/* A. Workflow Canvas */}
      <div className="card">
        <div className="card-header" style={{ marginBottom: 6 }}>
          <div>
            <div className="section-eyebrow">Real-Time SSE Orchestration</div>
            <h3 className="card-title">A. Agent Workflow Canvas (SSE Real-Time State)</h3>
          </div>
          <span className={`badge ${statusStyle(workflow?.status || "waiting").badge}`}>
            Workflow: {(workflow?.status || "IDLE").toUpperCase()}
          </span>
        </div>
        <div className="progress-strip" style={{ marginBottom: 14 }} aria-label="Agent workflow progression">
          {AGENT_ORDER.map((aid) => {
            const st = workflow?.agents?.[aid]?.status || "waiting";
            const cls =
              st === "completed"
                ? "done"
                : st === "running"
                ? "running"
                : st === "rejected"
                ? "rejected"
                : st === "failed"
                ? "failed"
                : "";
            return <div key={aid} className={`progress-seg ${cls}`} title={`${aid}: ${st}`} />;
          })}
        </div>
        <div className="agent-canvas-grid">
          {AGENT_ORDER.map((aid, idx) => {
            const ag = workflow?.agents?.[aid];
            const st = ag?.status || "waiting";
            const sty = statusStyle(st);
            const isSelected = selectedAgentId === aid;
            const isFailed = st === "failed";
            return (
              <button
                key={aid}
                onClick={() => setSelectedAgentId(aid)}
                style={{
                  textAlign: "left",
                  padding: "13px 14px",
                  minHeight: 112,
                  borderRadius: 10,
                  background: sty.bg,
                  border: `${isSelected ? "2px" : "1px"} solid ${isSelected ? "#FFB547" : sty.border}`,
                  boxShadow: isSelected ? "0 0 0 3px rgba(255, 181, 71, 0.34)" : sty.ring,
                  cursor: "pointer",
                  display: "flex",
                  flexDirection: "column",
                  justifyContent: "space-between",
                  gap: 6,
                  transition: "transform 140ms ease, box-shadow 140ms ease, border-color 140ms ease",
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 6 }}>
                  <span style={{ fontWeight: 700, fontSize: 12.75, color: isFailed ? "#FBF8F2" : "#16284C", lineHeight: 1.25 }}>
                    {idx + 1}. {ag?.agent_name || aid}
                  </span>
                </div>
                <div style={{ fontSize: 11.25, color: isFailed ? "#BAC4D6" : "#3E5888", lineHeight: 1.35 }}>{ag?.role || "Specialist"}</div>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginTop: 2 }}>
                  <span className={`badge ${sty.badge}`}>{st.toUpperCase()}</span>
                  {ag?.duration_ms !== undefined && ag?.duration_ms !== null && (
                    <span className="mono" style={{ fontSize: 10.75, color: isFailed ? "#FFB547" : "#3E5888" }}>
                      {ag.duration_ms.toFixed(0)}ms
                    </span>
                  )}
                </div>
              </button>
            );
          })}
        </div>
      </div>

      {/* B. Agent Activity Panel & C. Agent Communication Stream */}
      <div className="grid grid-2">
        <div className="card">
          <div className="card-header">
            <h3 className="card-title">
              B. Agent Activity Panel — {selectedAgent?.agent_name || selectedAgentId}
            </h3>
            {selectedAgent && (
              <span className={`badge ${statusStyle(selectedAgent.status).badge}`}>
                {selectedAgent.status.toUpperCase()}
              </span>
            )}
          </div>
          {selectedAgent ? (
            <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
              <div className="grid grid-2" style={{ gap: 8 }}>
                <div>
                  <div className="kpi-label">Current Task</div>
                  <div style={{ fontWeight: 600, fontSize: 13 }}>{selectedAgent.current_task}</div>
                </div>
                <div>
                  <div className="kpi-label">Model Used &amp; Duration</div>
                  <div className="mono">
                    {selectedAgent.model_used || "—"} ·{" "}
                    {selectedAgent.duration_ms !== null && selectedAgent.duration_ms !== undefined
                      ? `${selectedAgent.duration_ms.toFixed(1)} ms`
                      : "—"}
                  </div>
                </div>
              </div>

              <div className="kpi-sub">
                Started: <span className="mono">{selectedAgent.started_at || "—"}</span> · Completed:{" "}
                <span className="mono">{selectedAgent.completed_at || "—"}</span>
              </div>

              <div>
                <div className="kpi-label" style={{ marginBottom: 4 }}>
                  Actual Tool Calls ({selectedAgent.tool_calls.length})
                </div>
                {selectedAgent.tool_calls.length > 0 ? (
                  <div className="table-wrap">
                    <table>
                      <thead>
                        <tr>
                          <th>Tool</th>
                          <th>Status</th>
                          <th>Duration</th>
                          <th>Response Summary</th>
                        </tr>
                      </thead>
                      <tbody>
                        {selectedAgent.tool_calls.map((tc, i) => (
                          <tr key={i}>
                            <td className="mono">{tc.tool_name}</td>
                            <td className="mono">{tc.status_code ?? "ERR"}</td>
                            <td className="mono">{tc.duration_ms.toFixed(1)}ms</td>
                            <td className="mono" style={{ maxWidth: 220, overflow: "hidden", textOverflow: "ellipsis" }}>
                              {tc.error ? tc.error : JSON.stringify(tc.response_summary)}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <div className="kpi-sub">No tool calls recorded for this agent yet.</div>
                )}
              </div>

              <div>
                <div className="kpi-label" style={{ marginBottom: 4 }}>
                  Structured Agent &amp; LLM Output
                </div>
                <pre
                  className="hash-box"
                  style={{
                    maxHeight: 210,
                    overflow: "auto",
                    margin: 0,
                  }}
                >
                  {JSON.stringify(selectedAgent.structured_output, null, 2)}
                </pre>
              </div>
            </div>
          ) : (
            <div className="kpi-sub">Start a workflow or select an agent node above to inspect execution details.</div>
          )}
        </div>

        <div className="card">
          <div className="card-header">
            <h3 className="card-title">C. Agent Communication Stream</h3>
            <span className="badge badge-info">{workflow?.messages?.length || 0} messages</span>
          </div>
          <div style={{ maxHeight: 420, overflowY: "auto", display: "flex", flexDirection: "column", gap: 8 }}>
            {(workflow?.messages || []).map((m) => (
              <div
                key={m.message_id}
                className="card-inset"
                style={{ padding: 10 }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", fontSize: 11.5, marginBottom: 4 }}>
                  <span className="mono" style={{ fontWeight: 700, color: "var(--navy-800)" }}>
                    {m.sender} → {m.receiver}
                  </span>
                  <span className="mono" style={{ color: "var(--navy-400)" }}>
                    {new Date(m.timestamp).toLocaleTimeString()}
                  </span>
                </div>
                <div style={{ fontSize: 13, color: "var(--navy-950)" }}>{m.content}</div>
                <div className="mono" style={{ fontSize: 11, color: "var(--navy-500)", marginTop: 4 }}>
                  Exp: {m.experiment_id} · Refs: {m.evidence_refs.join(", ") || "—"}
                </div>
              </div>
            ))}
            {(!workflow?.messages || workflow.messages.length === 0) && (
              <div className="kpi-sub">No inter-agent messages exchanged yet.</div>
            )}
          </div>
        </div>
      </div>

      {/* D. Live Execution Timeline & E. Final Diagnostic Decision */}
      <div className="grid grid-2">
        <div className="card">
          <div className="card-header">
            <h3 className="card-title">D. Live Execution Timeline (SSE Events)</h3>
            <span className="badge badge-neutral">{workflow?.events?.length || 0} events</span>
          </div>
          <div style={{ maxHeight: 320, overflowY: "auto" }}>
            <table>
              <thead>
                <tr>
                  <th>Time</th>
                  <th>Type</th>
                  <th>Event Message</th>
                </tr>
              </thead>
              <tbody>
                {[...(workflow?.events || [])].reverse().map((ev) => (
                  <tr key={ev.event_id}>
                    <td className="mono">{new Date(ev.timestamp).toLocaleTimeString()}</td>
                    <td className="mono">{ev.event_type}</td>
                    <td>{ev.message}</td>
                  </tr>
                ))}
                {(!workflow?.events || workflow.events.length === 0) && (
                  <tr>
                    <td colSpan={3} style={{ color: "var(--navy-400)" }}>Awaiting workflow events.</td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>

        <div className="card">
          <div className="card-header">
            <h3 className="card-title">E. Final Diagnostic Decision</h3>
            {workflow?.final_decision && (
              <span
                className={`badge ${
                  workflow.final_decision.verdict === "ACCEPT"
                    ? "badge-ok"
                    : workflow.final_decision.verdict === "ABSTAIN"
                    ? "badge-warn"
                    : "badge-err"
                }`}
              >
                {workflow.final_decision.verdict}
              </span>
            )}
          </div>
          {workflow?.final_decision ? (
            <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
              <div className="grid grid-2" style={{ gap: 8 }}>
                <div>
                  <div className="kpi-label">Leading / Accepted Hypothesis</div>
                  <div className="mono" style={{ fontWeight: 700 }}>
                    {workflow.final_decision.accepted_hypothesis ||
                      `${workflow.final_decision.leading_hypothesis} (${(
                        workflow.final_decision.bayesian_posterior * 100
                      ).toFixed(1)}% Bayes)`}
                  </div>
                </div>
                <div>
                  <div className="kpi-label">Conformal Decision &amp; Set</div>
                  <div className="mono" style={{ fontWeight: 700 }}>
                    {workflow.final_decision.conformal_decision}: [
                    {workflow.final_decision.conformal_prediction_set.join(", ") || "∅"}]
                  </div>
                </div>
                <div>
                  <div className="kpi-label">Evidence Verification (Phase 7)</div>
                  <div className="mono" style={{ fontWeight: 700 }}>
                    {workflow.final_decision.evidence_gate_decision}
                  </div>
                </div>
                <div>
                  <div className="kpi-label">Counterfactual Safety (Phase 8)</div>
                  <div className="mono" style={{ fontWeight: 700 }}>
                    {workflow.final_decision.counterfactual_decision} (
                    {workflow.final_decision.counterfactual_safety_verdict || "N/A"})
                  </div>
                </div>
              </div>
              <div className="alert alert-info" style={{ marginBottom: 0 }}>
                <strong>Coordinator Summary:</strong> {workflow.final_decision.summary}
              </div>
              <div className="kpi-sub">
                Limitations: {workflow.final_decision.limitations.join(" ")}
              </div>
            </div>
          ) : (
            <div className="kpi-sub">
              Final authoritative decision appears here once the Decision Coordinator finishes.
            </div>
          )}
        </div>
      </div>

      {confirmFaultOpen && (
        <div className="modal-backdrop">
          <div className="modal">
            <h3 style={{ marginTop: 0 }}>Confirm Controlled Fault Injection &amp; Agent Run</h3>
            <p style={{ color: "var(--navy-500)" }}>
              This will inject <strong>broker_backlog</strong> (`visibility_delay_sec=2.2`) into the local Phase 1
              broker via Phase 2 and immediately launch the 8-agent Ollama workflow with the resulting experiment ID.
            </p>
            <div style={{ display: "flex", justifyContent: "flex-end", gap: 10, marginTop: 18 }}>
              <button className="btn" onClick={() => setConfirmFaultOpen(false)}>Cancel</button>
              <button className="btn btn-danger" onClick={handleInjectBrokerBacklog}>
                Confirm &amp; Start Agents
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
