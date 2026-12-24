import React from "react";
import type {
  DiagnosisResponse,
  InvestigationResult,
  RehearsalReport,
  TelemetrySample,
  TelemetrySnapshot,
  TimelinePhaseItem,
  VerificationReport,
  VerifiedDiagnosisResponse,
} from "../types/tracewise";
import { SparkChart } from "./SparkChart";

interface OverviewViewProps {
  snapshot: TelemetrySnapshot | null;
  history: TelemetrySample[];
  shipments: any[];
  experiments: any[];
  serviceHealthExtra: Record<string, string>;
  activeExperimentId: string;
  sampleSourceLabel: string;
  diagnosis: DiagnosisResponse | null;
  verified: VerifiedDiagnosisResponse | null;
  investigation: InvestigationResult | null;
  verification: VerificationReport | null;
  rehearsal: RehearsalReport | null;
  timeline: TimelinePhaseItem[];
  pipelineBusy: boolean;
  onRunFullLivePipeline: () => Promise<void>;
}

export const OverviewView: React.FC<OverviewViewProps> = ({
  snapshot,
  history,
  shipments,
  experiments,
  serviceHealthExtra,
  activeExperimentId,
  sampleSourceLabel,
  diagnosis,
  verified,
  investigation,
  verification,
  rehearsal,
  timeline,
  pipelineBusy,
  onRunFullLivePipeline,
}) => {
  const sm = snapshot?.services_metrics || {};
  const sh = snapshot?.services_health || {};
  const broker = sm.broker || {};
  const cons = sm.consumer || {};
  const proc = sm.processor || {};
  const val = sm.schema_validator || {};

  const activeExps = experiments.filter((e) => e.status === "RUNNING" || e.status === "VALIDATED");
  const bestConformal = verified?.conformal_scores?.length
    ? [...verified.conformal_scores].sort((a, b) => a.nonconformity_score - b.nonconformity_score)[0]
    : null;

  // Detect live operational anomalies from current snapshot
  const anomalies: string[] = [];
  if (Number(broker.pending_count ?? 0) > 2) anomalies.push(`Broker backlog=${broker.pending_count}`);
  if (Number(cons.latency_p99_ms ?? 0) > 500) anomalies.push(`Consumer p99=${Number(cons.latency_p99_ms).toFixed(0)}ms`);
  if (Number(proc.latency_p99_ms ?? 0) > 300) anomalies.push(`Processor p99=${Number(proc.latency_p99_ms).toFixed(0)}ms`);
  if (Number(val.error_rate ?? 0) > 0.02) anomalies.push(`Validator err=${(Number(val.error_rate) * 100).toFixed(1)}%`);

  const incidentDetected =
    activeExps.length > 0 ||
    anomalies.length > 0 ||
    (verified && verified.decision_status !== "NORMAL_OPERATION");

  const statusBadge = (status: TimelinePhaseItem["status"]) => {
    if (status === "completed") return "badge-ok";
    if (status === "running") return "badge-info";
    if (status === "rejected") return "badge-warn";
    if (status === "failed") return "badge-err";
    return "badge-neutral";
  };

  return (
    <div className="grid" style={{ gap: 18 }}>
      {/* Unified Control & Continuity Header */}
      <div className="card" style={{ borderLeft: "4px solid #1d4ed8" }}>
        <div className="card-header" style={{ marginBottom: 6 }}>
          <div>
            <h3 className="card-title">
              TRACEWISE 3.0 — Calibrated Differential Reenactment Overview
            </h3>
            <div className="kpi-sub">
              Mode: <strong>{sampleSourceLabel}</strong> · Active ID:{" "}
              <code className="mono">{activeExperimentId}</code> · Deterministic Diagnostic Services (No Autonomous LLM Agents)
            </div>
          </div>
          <button
            className="btn btn-primary"
            disabled={pipelineBusy}
            onClick={onRunFullLivePipeline}
          >
            {pipelineBusy ? "Running Phases 1–8 Live…" : "Run Live Diagnostic Pipeline (Phases 1–8)"}
          </button>
        </div>
      </div>

      {/* Existing Phase 1 Operational Metric Cards */}
      <div className="grid grid-4">
        <div className="card">
          <div className="kpi-label">Active Shipments (Processor DB)</div>
          <div className="kpi-value">{proc.extra?.total_shipments ?? shipments.length}</div>
          <div className="kpi-sub">
            Processed events: {proc.extra?.total_processed_events ?? "—"}
          </div>
        </div>

        <div className="card">
          <div className="kpi-label">Broker Pending Backlog</div>
          <div className="kpi-value">
            {broker.pending_count === undefined || broker.pending_count === null
              ? "MISSING"
              : broker.pending_count}
          </div>
          <div className="kpi-sub">
            Acked: {broker.acked_count ?? "—"} · DLQ: {broker.dead_letter_count ?? "—"}
          </div>
        </div>

        <div className="card">
          <div className="kpi-label">Processor / Consumer p99 Latency</div>
          <div className="kpi-value">
            {proc.latency_p99_ms !== undefined ? `${Number(proc.latency_p99_ms).toFixed(1)} ms` : "MISSING"}
          </div>
          <div className="kpi-sub">
            Consumer p99: {cons.latency_p99_ms !== undefined ? `${Number(cons.latency_p99_ms).toFixed(1)} ms` : "—"}
          </div>
        </div>

        <div className="card">
          <div className="kpi-label">Validator Error Rate &amp; Faults</div>
          <div className="kpi-value">
            {val.error_rate !== undefined ? `${(Number(val.error_rate) * 100).toFixed(2)}%` : "MISSING"}
          </div>
          <div className="kpi-sub">
            Active fault experiments: <strong>{activeExps.length}</strong>
          </div>
        </div>
      </div>

      {/* Part A: 10 Diagnostic Intelligence Summary Cards */}
      <div className="card">
        <div className="card-header">
          <h3 className="card-title">Diagnostic Intelligence Summary (Phases 2–8)</h3>
          <span className={`badge ${incidentDetected ? "badge-warn" : "badge-ok"}`}>
            {incidentDetected ? "INCIDENT / ANOMALY ACTIVE" : "NOMINAL"}
          </span>
        </div>
        <div className="grid grid-3" style={{ gap: 12 }}>
          <div style={{ padding: 10, background: "#f8fafc", borderRadius: 8, border: "1px solid #e2e8f0" }}>
            <div className="kpi-label">1. Active Incident Detection</div>
            <div style={{ fontWeight: 700, marginTop: 4 }}>
              {activeExps.length > 0
                ? `LIVE FAULT (${activeExps[0].faults?.map((f: any) => f.fault_type).join("+")})`
                : anomalies.length > 0
                ? "ANOMALY DETECTED"
                : "NORMAL"}
            </div>
          </div>

          <div style={{ padding: 10, background: "#f8fafc", borderRadius: 8, border: "1px solid #e2e8f0" }}>
            <div className="kpi-label">2. Current Experiment / Run ID</div>
            <div className="mono" style={{ fontWeight: 700, marginTop: 4 }}>{activeExperimentId}</div>
          </div>

          <div style={{ padding: 10, background: "#f8fafc", borderRadius: 8, border: "1px solid #e2e8f0" }}>
            <div className="kpi-label">3. Detected Anomalies</div>
            <div style={{ fontWeight: 600, marginTop: 4, fontSize: 12.5 }}>
              {anomalies.length > 0 ? anomalies.join(" · ") : "None above threshold"}
            </div>
          </div>

          <div style={{ padding: 10, background: "#f8fafc", borderRadius: 8, border: "1px solid #e2e8f0" }}>
            <div className="kpi-label">4. Twin Fingerprint Analysis</div>
            <div className="mono" style={{ fontWeight: 700, marginTop: 4, fontSize: 12, wordBreak: "break-word" }}>
              {bestConformal
                ? `Min Mahalanobis: ${bestConformal.hypothesis_id} (d=${bestConformal.nonconformity_score.toFixed(2)})`
                : diagnosis
                ? `${diagnosis.model_version} · Cov ${((diagnosis.observation_coverage ?? 0) * 100).toFixed(0)}%`
                : "Not run yet"}
            </div>
          </div>

          <div style={{ padding: 10, background: "#f8fafc", borderRadius: 8, border: "1px solid #e2e8f0" }}>
            <div className="kpi-label">5. Bayesian Top Hypotheses</div>
            <div className="mono" style={{ fontWeight: 700, marginTop: 4, fontSize: 12, wordBreak: "break-word" }}>
              {diagnosis?.posteriors?.length
                ? diagnosis.posteriors
                    .slice(0, 2)
                    .map((p) => `${p.hypothesis_id} (${(p.posterior_probability * 100).toFixed(1)}%)`)
                    .join(" | ")
                : "Not run yet"}
            </div>
          </div>

          <div style={{ padding: 10, background: "#f8fafc", borderRadius: 8, border: "1px solid #e2e8f0" }}>
            <div className="kpi-label">6. Conformal Prediction Set</div>
            <div className="mono" style={{ fontWeight: 700, marginTop: 4, fontSize: 12, wordBreak: "break-word" }}>
              {verified
                ? `[${verified.prediction_set_type}] ${verified.prediction_set.join(", ") || "∅"}`
                : "Not run yet"}
            </div>
          </div>

          <div style={{ padding: 10, background: "#f8fafc", borderRadius: 8, border: "1px solid #e2e8f0" }}>
            <div className="kpi-label">7. Current Diagnostic Decision</div>
            <div className="mono" style={{ fontWeight: 700, marginTop: 4 }}>
              {verified ? verified.decision_status : "PENDING"}
            </div>
          </div>

          <div style={{ padding: 10, background: "#f8fafc", borderRadius: 8, border: "1px solid #e2e8f0" }}>
            <div className="kpi-label">8. Investigation Progress</div>
            <div className="mono" style={{ fontWeight: 700, marginTop: 4 }}>
              {investigation
                ? `${investigation.queries_executed} queries · ΔH=${(
                    (investigation.initial_entropy ?? 0) - (investigation.final_entropy ?? 0)
                  ).toFixed(3)} nats`
                : "Not run yet"}
            </div>
          </div>

          <div style={{ padding: 10, background: "#f8fafc", borderRadius: 8, border: "1px solid #e2e8f0" }}>
            <div className="kpi-label">9. Evidence Verification Status</div>
            <div className="mono" style={{ fontWeight: 700, marginTop: 4 }}>
              {verification
                ? `${verification.gate_decision} (int=${verification.integrity_validation?.valid})`
                : "Not run yet"}
            </div>
          </div>

          <div style={{ padding: 10, background: "#f8fafc", borderRadius: 8, border: "1px solid #e2e8f0" }}>
            <div className="kpi-label">10. Counterfactual Safety Verdict</div>
            <div className="mono" style={{ fontWeight: 700, marginTop: 4 }}>
              {rehearsal
                ? `${rehearsal.decision}${
                    rehearsal.counterfactual_result?.safety_assessment?.verdict
                      ? ` (${rehearsal.counterfactual_result.safety_assessment.verdict})`
                      : ""
                  }`
                : "Not run yet"}
            </div>
          </div>
        </div>
      </div>

      {/* Part B: Central 8-Phase Diagnostic Workflow Panel */}
      <div className="card">
        <div className="card-header">
          <h3 className="card-title">Central Diagnostic Workflow (Phases 1–8)</h3>
          <span className="kpi-sub">Live status, unified ID, timestamps, and abstention/rejection reasons</span>
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Phase</th>
                <th>Status</th>
                <th>Experiment / Investigation ID</th>
                <th>Timestamp</th>
                <th>Observed Result / Abstention Reason</th>
              </tr>
            </thead>
            <tbody>
              {timeline.map((item) => (
                <tr key={item.phase}>
                  <td style={{ fontWeight: 600 }}>{item.phase}</td>
                  <td>
                    <span className={`badge ${statusBadge(item.status)}`}>
                      {item.status.toUpperCase()}
                    </span>
                  </td>
                  <td className="mono">{item.referenceId || activeExperimentId}</td>
                  <td className="mono">
                    {item.timestamp ? new Date(item.timestamp).toLocaleTimeString() : "—"}
                  </td>
                  <td>{item.detail}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Operational Charts */}
      <div className="grid grid-4">
        <SparkChart
          title="Broker Pending Backlog"
          unit="msgs"
          values={history.map((h) => h.broker_pending_count)}
          color="#1d4ed8"
        />
        <SparkChart
          title="Consumer p99 Latency"
          unit="ms"
          values={history.map((h) => h.consumer_latency_p99_ms)}
          color="#047857"
        />
        <SparkChart
          title="Processor p99 Latency"
          unit="ms"
          values={history.map((h) => h.processor_latency_p99_ms)}
          color="#6d28d9"
        />
        <SparkChart
          title="Producer Throughput"
          unit="rps"
          values={history.map((h) => h.producer_throughput_rps)}
          color="#b45309"
        />
      </div>

      {/* Live Service Health & Recent Shipments */}
      <div className="grid grid-2">
        <div className="card">
          <div className="card-header">
            <h3 className="card-title">Live Service Health (Phases 1–8)</h3>
            <span className="kpi-sub">
              Last scrape: {snapshot?.last_scrape_at ? new Date(snapshot.last_scrape_at).toLocaleTimeString() : "—"}
            </span>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Service</th>
                  <th>Status</th>
                  <th>Probe Latency</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(sh).map(([name, item]) => (
                  <tr key={name}>
                    <td className="mono">{name}</td>
                    <td>
                      <span className={`badge ${item.status === "UP" ? "badge-ok" : "badge-err"}`}>
                        {item.status}
                      </span>
                    </td>
                    <td className="mono">
                      {item.probe_latency_ms !== undefined ? `${item.probe_latency_ms.toFixed(2)} ms` : "—"}
                    </td>
                  </tr>
                ))}
                {Object.entries(serviceHealthExtra).map(([name, st]) => (
                  <tr key={name}>
                    <td className="mono">{name}</td>
                    <td>
                      <span className={`badge ${st === "healthy" || st === "ok" ? "badge-ok" : "badge-err"}`}>
                        {st.toUpperCase()}
                      </span>
                    </td>
                    <td className="mono">API Ready</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="card">
          <div className="card-header">
            <h3 className="card-title">Recent Shipments (Operational Processor)</h3>
            <span className="badge badge-info">{shipments.length} shown</span>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Shipment ID</th>
                  <th>Status</th>
                  <th>Last Event</th>
                </tr>
              </thead>
              <tbody>
                {shipments.slice(0, 8).map((s, i) => (
                  <tr key={s.shipment_id || i}>
                    <td className="mono">{s.shipment_id}</td>
                    <td>
                      <span className="badge badge-neutral">{s.status || s.current_state || "PROCESSED"}</span>
                    </td>
                    <td className="mono">
                      {s.updated_at ? new Date(s.updated_at).toLocaleTimeString() : s.last_event_id || "—"}
                    </td>
                  </tr>
                ))}
                {shipments.length === 0 && (
                  <tr>
                    <td colSpan={3} style={{ color: "#64748b" }}>
                      No shipment records returned by processor yet.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
};
