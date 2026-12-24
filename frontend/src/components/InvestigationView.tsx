import React, { useState } from "react";
import { api } from "../api/client";
import type { InvestigationResult, TelemetrySample } from "../types/tracewise";

interface InvestigationViewProps {
  queryCatalogue: any[];
  capturedSamples: TelemetrySample[];
  investigation: InvestigationResult | null;
  onRunInvestigation: (policy: string) => Promise<void>;
  busy: boolean;
}

export const InvestigationView: React.FC<InvestigationViewProps> = ({
  queryCatalogue,
  capturedSamples,
  investigation,
  onRunInvestigation,
  busy,
}) => {
  const [policy, setPolicy] = useState("cost_aware_ig");
  const [singleQueryId, setSingleQueryId] = useState("Q_BROKER_QUEUE");
  const [singleObs, setSingleObs] = useState<any | null>(null);
  const [qBusy, setQBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const handleExecSingle = async () => {
    setQBusy(true);
    setErr(null);
    try {
      const res = await api.executeQuery(singleQueryId);
      setSingleObs(res);
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setQBusy(false);
    }
  };

  return (
    <div className="grid" style={{ gap: 18 }}>
      <div className="card">
        <div className="card-header">
          <div>
            <h3 className="card-title">Information-Gain Investigation Planner (Phase 6)</h3>
            <div className="kpi-sub">
              Strictly read-only HTTP &amp; SQLite connectors (`query_only=ON`).
            </div>
          </div>
          <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
            <select className="select" value={policy} onChange={(e) => setPolicy(e.target.value)}>
              <option value="cost_aware_ig">cost_aware_ig</option>
              <option value="ig_only">ig_only</option>
              <option value="fixed_priority">fixed_priority</option>
              <option value="random">random</option>
            </select>
            <button
              className="btn btn-primary"
              disabled={busy || capturedSamples.length === 0}
              onClick={() => onRunInvestigation(policy)}
            >
              {busy ? "Running Adaptive Investigation…" : "Run Adaptive Investigation"}
            </button>
          </div>
        </div>

        {capturedSamples.length === 0 && (
          <div className="alert alert-warn" style={{ marginBottom: 0 }}>
            Capture live telemetry or load a sample in <strong>Diagnostic Intelligence</strong> first to run an adaptive investigation.
          </div>
        )}
      </div>

      {investigation && (
        <div className="card">
          <div className="card-header">
            <h3 className="card-title">Investigation Result ({investigation.selection_policy})</h3>
            <div style={{ display: "flex", gap: 8 }}>
              <span className="badge badge-info">{investigation.final_status}</span>
              <span
                className={`badge ${investigation.conformal_guarantee_preserved ? "badge-ok" : "badge-warn"}`}
              >
                {investigation.conformal_guarantee_preserved
                  ? "Conformal Guarantee Preserved"
                  : "Adaptive: Conformal Guarantee Not Preserved"}
              </span>
            </div>
          </div>

          <div className="grid grid-4" style={{ marginBottom: 14 }}>
            <div>
              <div className="kpi-label">Queries Executed</div>
              <div className="kpi-value" style={{ fontSize: 20 }}>{investigation.queries_executed}</div>
            </div>
            <div>
              <div className="kpi-label">Total Cost / Latency</div>
              <div className="kpi-value" style={{ fontSize: 20 }}>
                {Number(investigation.total_cost ?? 0).toFixed(2)} / {Number(investigation.total_latency_ms ?? 0).toFixed(1)} ms
              </div>
            </div>
            <div>
              <div className="kpi-label">Initial → Final Entropy</div>
              <div className="kpi-value" style={{ fontSize: 20 }}>
                {Number(investigation.initial_entropy ?? 0).toFixed(3)} → {Number(investigation.final_entropy ?? 0).toFixed(3)}
              </div>
            </div>
            <div>
              <div className="kpi-label">Entropy Reduction</div>
              <div className="kpi-value" style={{ fontSize: 20 }}>
                {(Number(investigation.initial_entropy ?? 0) - Number(investigation.final_entropy ?? 0)).toFixed(3)} nats
              </div>
            </div>
          </div>

          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Step</th>
                  <th>Query ID</th>
                  <th>Target Service</th>
                  <th>Observed Value</th>
                  <th>Expected IG</th>
                  <th>Actual ΔH</th>
                </tr>
              </thead>
              <tbody>
                {investigation.steps.map((s) => (
                  <tr key={s.step_index}>
                    <td className="mono">#{s.step_index + 1}</td>
                    <td className="mono">{s.query_id}</td>
                    <td className="mono">{s.observation?.target_service || "—"}</td>
                    <td className="mono">
                      {s.observation?.value === null || s.observation?.value === undefined
                        ? <span className="badge badge-warn">MISSING</span>
                        : s.observation.value.toFixed(4)}
                    </td>
                    <td className="mono">{s.expected_ig.toFixed(4)}</td>
                    <td className="mono">{s.actual_entropy_reduction.toFixed(4)}</td>
                  </tr>
                ))}
                {investigation.steps.length === 0 && (
                  <tr>
                    <td colSpan={6} style={{ color: "#64748b" }}>
                      No adaptive queries executed (diagnosis already accepted or abstained before query loop).
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <div className="card">
        <div className="card-header">
          <h3 className="card-title">Direct Read-Only Query Execution</h3>
          <div style={{ display: "flex", gap: 8 }}>
            <select
              className="select"
              value={singleQueryId}
              onChange={(e) => setSingleQueryId(e.target.value)}
            >
              {(queryCatalogue.length > 0
                ? queryCatalogue
                : [{ query_id: "Q_BROKER_QUEUE" }, { query_id: "Q_PRODUCER_RATE" }]
              ).map((q) => (
                <option key={q.query_id} value={q.query_id}>
                  {q.query_id} ({q.target_service || "service"})
                </option>
              ))}
            </select>
            <button className="btn" disabled={qBusy} onClick={handleExecSingle}>
              {qBusy ? "Querying…" : "Execute Read-Only Query"}
            </button>
          </div>
        </div>
        {err && <div className="alert alert-err">{err}</div>}
        {singleObs && (
          <pre className="mono" style={{ background: "#f8fafc", padding: 12, borderRadius: 8, overflowX: "auto" }}>
            {JSON.stringify(singleObs, null, 2)}
          </pre>
        )}
      </div>
    </div>
  );
};
