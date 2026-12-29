import React, { useState } from "react";
import { api } from "../api/client";
import type { TelemetrySample, TelemetrySnapshot } from "../types/tracewise";

interface LiveOperationsViewProps {
  snapshot: TelemetrySnapshot | null;
  latestSample: TelemetrySample | null;
  shipments: any[];
  faultCatalogue: any;
  experiments: any[];
  controllerToken: string;
  onTokenChange: (t: string) => void;
  onRefreshFaults: () => Promise<void>;
  onTimelineUpdate: (phase: string, status: "completed" | "failed" | "running", detail: string, refId?: string) => void;
}

const fmtVal = (val: number | null | undefined, suffix = "") => {
  if (val === null || val === undefined) {
    return <span className="badge badge-warn">MISSING (null)</span>;
  }
  return (
    <span className="mono">
      {Number.isInteger(val) ? val : val.toFixed(4)}
      {suffix}
    </span>
  );
};

export const LiveOperationsView: React.FC<LiveOperationsViewProps> = ({
  snapshot,
  latestSample,
  shipments,
  faultCatalogue,
  experiments,
  controllerToken,
  onTokenChange,
  onRefreshFaults,
  onTimelineUpdate,
}) => {
  const [selectedFault, setSelectedFault] = useState("broker_backlog");
  const [seed, setSeed] = useState(9101);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ type: "ok" | "err"; text: string } | null>(null);

  const catalogueKeys = faultCatalogue?.faults ? Object.keys(faultCatalogue.faults) : [
    "producer_slowdown",
    "broker_backlog",
    "consumer_slowdown",
    "schema_corruption",
    "processor_slowdown",
  ];

  const handleStartConfirmed = async () => {
    setConfirmOpen(false);
    setBusy(true);
    setMsg(null);
    try {
      const created = await api.createExperiment(controllerToken, {
        faults: [{ fault_type: selectedFault, parameters: {} }],
        seed,
      });
      const started = await api.startExperiment(controllerToken, created.experiment_id);
      setMsg({
        type: "ok",
        text: `Experiment ${started.experiment_id} (${selectedFault}) started. Status: ${started.status}`,
      });
      onTimelineUpdate("Phase 2 Fault Injection", "running", `Injected ${selectedFault}`, started.experiment_id);
      await onRefreshFaults();
    } catch (err: any) {
      setMsg({ type: "err", text: err.message });
    } finally {
      setBusy(false);
    }
  };

  const handleStop = async (expId: string) => {
    setBusy(true);
    setMsg(null);
    try {
      const stopped = await api.stopExperiment(controllerToken, expId);
      setMsg({ type: "ok", text: `Experiment ${expId} stopped. Status: ${stopped.status}` });
      onTimelineUpdate("Phase 2 Fault Injection", "completed", `Stopped ${expId} (${stopped.status})`, expId);
      await onRefreshFaults();
    } catch (err: any) {
      setMsg({ type: "err", text: err.message });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="grid" style={{ gap: 18 }}>
      <div className="grid grid-2">
        <div className="card">
          <div className="card-header">
            <h3 className="card-title">Live Telemetry Sample (Missing vs. Zero Distinguished)</h3>
            <span className="mono">{snapshot?.observation_timestamp || "—"}</span>
          </div>
          {latestSample ? (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Telemetry Metric</th>
                    <th>Observed Value</th>
                  </tr>
                </thead>
                <tbody>
                  <tr><td>producer_throughput_rps</td><td>{fmtVal(latestSample.producer_throughput_rps, " rps")}</td></tr>
                  <tr><td>broker_pending_count</td><td>{fmtVal(latestSample.broker_pending_count)}</td></tr>
                  <tr><td>broker_dead_letter_count</td><td>{fmtVal(latestSample.broker_dead_letter_count)}</td></tr>
                  <tr><td>consumer_latency_p99_ms</td><td>{fmtVal(latestSample.consumer_latency_p99_ms, " ms")}</td></tr>
                  <tr><td>validator_error_rate</td><td>{fmtVal(latestSample.validator_error_rate)}</td></tr>
                  <tr><td>processor_latency_p99_ms</td><td>{fmtVal(latestSample.processor_latency_p99_ms, " ms")}</td></tr>
                  <tr><td>unhealthy_service_count</td><td>{fmtVal(latestSample.unhealthy_service_count)}</td></tr>
                </tbody>
              </table>
            </div>
          ) : (
            <div className="alert alert-warn">No live telemetry snapshot available yet.</div>
          )}
        </div>

        <div className="card">
          <div className="card-header">
            <h3 className="card-title">Controlled Fault Injection (Phase 2)</h3>
            <span className="badge badge-purple">Authenticated</span>
          </div>
          {msg && (
            <div className={`alert ${msg.type === "ok" ? "alert-ok" : "alert-err"}`}>{msg.text}</div>
          )}
          <div style={{ display: "flex", flexDirection: "column", gap: 10, marginBottom: 14 }}>
            <label style={{ fontSize: 12, fontWeight: 600 }}>
              Controller Token (`X-Fault-Controller-Token`)
              <input
                className="input"
                style={{ width: "100%", marginTop: 4 }}
                type="password"
                value={controllerToken}
                onChange={(e) => onTokenChange(e.target.value)}
              />
            </label>
            <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
              <label style={{ flex: 1, fontSize: 12, fontWeight: 600 }}>
                Fault Type
                <select
                  className="select"
                  style={{ width: "100%", marginTop: 4 }}
                  value={selectedFault}
                  onChange={(e) => setSelectedFault(e.target.value)}
                >
                  {catalogueKeys.map((k) => (
                    <option key={k} value={k}>{k}</option>
                  ))}
                </select>
              </label>
              <label style={{ width: 120, fontSize: 12, fontWeight: 600 }}>
                Seed
                <input
                  className="input"
                  style={{ width: "100%", marginTop: 4 }}
                  type="number"
                  value={seed}
                  onChange={(e) => setSeed(Number(e.target.value))}
                />
              </label>
            </div>
            <div>
              <button
                className="btn btn-danger"
                disabled={busy}
                onClick={() => setConfirmOpen(true)}
              >
                Inject Controlled Fault…
              </button>
            </div>
          </div>

          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Experiment ID</th>
                  <th>Fault(s)</th>
                  <th>Status</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {experiments.slice(0, 6).map((exp) => (
                  <tr key={exp.experiment_id}>
                    <td className="mono">{exp.experiment_id}</td>
                    <td className="mono">
                      {(exp.faults || []).map((f: any) => f.fault_type).join(" + ") || "—"}
                    </td>
                    <td>
                      <span className={`badge ${exp.status === "RUNNING" ? "badge-err" : "badge-neutral"}`}>
                        {exp.status}
                      </span>
                    </td>
                    <td>
                      {exp.status === "RUNNING" && (
                        <button
                          className="btn"
                          style={{ padding: "4px 10px", fontSize: 12 }}
                          disabled={busy}
                          onClick={() => handleStop(exp.experiment_id)}
                        >
                          Stop &amp; Recover
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
                {experiments.length === 0 && (
                  <tr>
                    <td colSpan={4} style={{ color: "var(--navy-400)" }}>
                      No fault experiments recorded in local runtime yet.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <div className="card">
        <div className="card-header">
          <h3 className="card-title">Live Shipment Lifecycle Records</h3>
          <span className="kpi-sub">Source: `GET :8005/shipments`</span>
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Shipment ID</th>
                <th>Origin → Destination</th>
                <th>Status</th>
                <th>Event Count / Updated</th>
              </tr>
            </thead>
            <tbody>
              {shipments.map((s, idx) => (
                <tr key={s.shipment_id || idx}>
                  <td className="mono">{s.shipment_id}</td>
                  <td>{s.origin && s.destination ? `${s.origin} → ${s.destination}` : "Logistics Stream"}</td>
                  <td><span className="badge badge-info">{s.status || "PROCESSED"}</span></td>
                  <td className="mono">{s.updated_at || s.last_event_id || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {confirmOpen && (
        <div className="modal-backdrop">
          <div className="modal">
            <h3 style={{ marginTop: 0 }}>Confirm Controlled Fault Injection</h3>
            <p style={{ color: "var(--navy-500)" }}>
              You are about to inject <strong>{selectedFault}</strong> (seed <code>{seed}</code>) into the isolated
              local Phase 1 runtime via Phase 2. Ground truth is stored in <code>data/local_runtime/ground_truth.db</code>.
            </p>
            <div style={{ display: "flex", justifyContent: "flex-end", gap: 10, marginTop: 18 }}>
              <button className="btn" onClick={() => setConfirmOpen(false)}>Cancel</button>
              <button className="btn btn-danger" onClick={handleStartConfirmed}>Confirm &amp; Inject</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
