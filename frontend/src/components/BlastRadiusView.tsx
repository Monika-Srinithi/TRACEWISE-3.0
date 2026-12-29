import React from "react";
import { Network } from "lucide-react";
import type { TelemetrySnapshot } from "../types/tracewise";

interface BlastRadiusViewProps {
  snapshot: TelemetrySnapshot | null;
  shipmentsCount: number;
  activeHypothesis?: string | null;
}

const EDGES: Array<[string, string, string]> = [
  ["producer", "broker", "HTTP POST"],
  ["broker", "consumer", "Stream poll"],
  ["consumer", "schema_validator", "Validate"],
  ["consumer", "processor", "Process"],
  ["telemetry", "producer", "Scrape (RO)"],
  ["telemetry", "broker", "Scrape (RO)"],
  ["telemetry", "consumer", "Scrape (RO)"],
  ["telemetry", "schema_validator", "Scrape (RO)"],
  ["telemetry", "processor", "Scrape (RO)"],
];

const DIRECT_BY_HYP: Record<string, string[]> = {
  producer_slowdown: ["producer"],
  broker_backlog: ["broker"],
  consumer_slowdown: ["consumer"],
  schema_corruption: ["producer", "schema_validator"],
  processor_slowdown: ["processor"],
};

const DOWNSTREAM_BY_DIRECT: Record<string, string[]> = {
  producer: ["broker", "consumer", "schema_validator", "processor"],
  broker: ["consumer", "schema_validator", "processor"],
  consumer: ["schema_validator", "processor"],
  schema_validator: ["processor"],
  processor: [],
};

export const BlastRadiusView: React.FC<BlastRadiusViewProps> = ({
  snapshot,
  shipmentsCount,
  activeHypothesis,
}) => {
  const activeParts = (activeHypothesis || "")
    .replace(/^PAIR::/, "")
    .split("+")
    .filter(Boolean);
  const directSet = new Set<string>(
    activeParts.flatMap((p) => DIRECT_BY_HYP[p] || [])
  );
  const downstreamSet = new Set<string>();
  directSet.forEach((d) => {
    (DOWNSTREAM_BY_DIRECT[d] || []).forEach((ds) => {
      if (!directSet.has(ds)) downstreamSet.add(ds);
    });
  });

  const nodes = [
    { id: "producer", label: "Producer API", port: ":8001", x: 96, y: 120 },
    { id: "broker", label: "Event Broker", port: ":8002", x: 286, y: 120 },
    { id: "consumer", label: "Consumer", port: ":8003", x: 476, y: 120 },
    { id: "schema_validator", label: "Schema Validator", port: ":8004", x: 690, y: 62 },
    { id: "processor", label: "Processor", port: ":8005", x: 690, y: 184 },
    { id: "telemetry", label: "Telemetry Collector", port: ":8006 (RO)", x: 382, y: 274 },
  ];

  const nodeById = Object.fromEntries(nodes.map((n) => [n.id, n]));
  const health = snapshot?.services_health || {};
  const metrics = snapshot?.services_metrics || {};

  // Strict 3-family palette: Deep Navy (#16284C), Warm Amber (#FFB547), Cream White (#F7F2E8)
  const nodeFill = (id: string) => {
    if (directSet.has(id)) return "#FFB547";
    if (downstreamSet.has(id)) return "#F7F2E8";
    return "#1E3461";
  };
  const nodeStroke = (id: string) => {
    if (directSet.has(id)) return "#FFE4BD";
    if (downstreamSet.has(id)) return "#FFB547";
    return "#63789F";
  };
  const nodeTitleInk = (id: string) => {
    if (directSet.has(id) || downstreamSet.has(id)) return "#0C1830";
    return "#F7F2E8";
  };
  const nodeSubInk = (id: string) => {
    if (directSet.has(id)) return "#16284C";
    if (downstreamSet.has(id)) return "#3E5888";
    return "#BAC4D6";
  };

  return (
    <div className="grid" style={{ gap: 18 }}>
      <div className="card card-hero">
        <div className="card-header" style={{ marginBottom: 14 }}>
          <div>
            <div className="section-eyebrow" style={{ color: "var(--amber-500)" }}>
              Service Topology &amp; Dependency Impact
            </div>
            <h3 className="card-title" style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 16 }}>
              <Network size={18} /> Blast-Radius Intelligence
            </h3>
            <div className="kpi-sub">
              Focus Hypothesis: <code className="mono">{activeHypothesis || "baseline (no fault active)"}</code> · Shipments Observed: <strong>{shipmentsCount}</strong>
            </div>
          </div>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <span className="badge" style={{ background: "#FFB547", color: "#0C1830", borderColor: "#C47F0F" }}>Direct Target</span>
            <span className="badge" style={{ background: "#F7F2E8", color: "#0C1830", borderColor: "#FFB547" }}>Inferred Downstream</span>
            <span className="badge" style={{ background: "#1E3461", color: "#F7F2E8", borderColor: "#63789F" }}>Observed / Baseline</span>
          </div>
        </div>

        <div style={{ overflowX: "auto", background: "#0C1830", borderRadius: 10, border: "1px solid rgba(255, 181, 71, 0.28)", padding: "14px 10px" }}>
          <svg viewBox="0 0 820 326" style={{ width: "100%", maxWidth: 900, display: "block", margin: "0 auto" }}>
            <defs>
              <marker id="tw-arrow" markerWidth="8" markerHeight="8" refX="7" refY="3" orient="auto">
                <path d="M0,0 L0,6 L8,3 z" fill="#FFB547" />
              </marker>
              <marker id="tw-arrow-muted" markerWidth="8" markerHeight="8" refX="7" refY="3" orient="auto">
                <path d="M0,0 L0,6 L8,3 z" fill="#8E9EB9" />
              </marker>
            </defs>
            {EDGES.slice(0, 4).map(([from, to, lbl]) => {
              const a = nodeById[from];
              const b = nodeById[to];
              const hot = directSet.has(from) || downstreamSet.has(from);
              const x1 = a.x + 70;
              const y1 = a.y;
              const x2 = b.x - 70;
              const y2 = b.y;
              const mx = (x1 + x2) / 2;
              const pathD = y1 === y2
                ? `M ${x1} ${y1} L ${x2} ${y2}`
                : `M ${x1} ${y1} C ${mx} ${y1}, ${mx} ${y2}, ${x2} ${y2}`;
              return (
                <g key={`${from}-${to}`}>
                  <path
                    d={pathD}
                    fill="none"
                    stroke={hot ? "#FFB547" : "#8E9EB9"}
                    strokeWidth={hot ? 2.2 : 1.5}
                    markerEnd={hot ? "url(#tw-arrow)" : "url(#tw-arrow-muted)"}
                  />
                  <text x={mx} y={(y1 + y2) / 2 - 10} fontSize={9.5} fill="#BAC4D6" textAnchor="middle">
                    {lbl}
                  </text>
                </g>
              );
            })}
            {EDGES.slice(4).map(([from, to]) => {
              const a = nodeById[from];
              const b = nodeById[to];
              return (
                <line
                  key={`${from}-${to}`}
                  x1={a.x}
                  y1={a.y - 24}
                  x2={b.x}
                  y2={b.y + 24}
                  stroke="#3E5888"
                  strokeWidth={1.1}
                  strokeDasharray="4 4"
                />
              );
            })}
            {nodes.map((n) => {
              const hStatus = health[n.id]?.status || "UNKNOWN";
              const role = directSet.has(n.id) ? " · DIRECT" : downstreamSet.has(n.id) ? " · INFERRED" : "";
              return (
                <g key={n.id}>
                  <rect
                    x={n.x - 70}
                    y={n.y - 24}
                    width={140}
                    height={48}
                    rx={8}
                    fill={nodeFill(n.id)}
                    stroke={nodeStroke(n.id)}
                    strokeWidth={directSet.has(n.id) ? 2.6 : 1.8}
                  />
                  <text x={n.x} y={n.y - 4} fontSize={11} fontWeight={700} fill={nodeTitleInk(n.id)} textAnchor="middle">
                    {n.label}
                  </text>
                  <text x={n.x} y={n.y + 13} fontSize={9.5} fill={nodeSubInk(n.id)} textAnchor="middle">
                    {n.port} · {hStatus}{role}
                  </text>
                </g>
              );
            })}
          </svg>
        </div>
      </div>

      <div className="grid grid-3">
        <div className="card">
          <div className="section-eyebrow">Observed Data</div>
          <div className="card-title" style={{ marginBottom: 10 }}>Live Service Telemetry</div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Service</th>
                  <th>Health</th>
                  <th>p99 / Err</th>
                </tr>
              </thead>
              <tbody>
                {["producer", "broker", "consumer", "schema_validator", "processor"].map((svc) => {
                  const m = (metrics as any)[svc] || {};
                  const st = health[svc]?.status || "UNKNOWN";
                  return (
                    <tr key={svc}>
                      <td className="mono">{svc}</td>
                      <td>
                        <span className={`badge ${st === "UP" ? "badge-ok" : "badge-err"}`}>{st}</span>
                      </td>
                      <td className="mono">
                        {m.latency_p99_ms !== undefined ? `${Number(m.latency_p99_ms).toFixed(0)}ms` : "—"} ·{" "}
                        {m.error_rate !== undefined ? `${(Number(m.error_rate) * 100).toFixed(1)}%` : "—"}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>

        <div className="card">
          <div className="section-eyebrow">Topology Inference</div>
          <div className="card-title" style={{ marginBottom: 10 }}>Inferred Downstream Scope</div>
          <ul style={{ margin: 0, paddingLeft: 18 }}>
            {Array.from(downstreamSet).length > 0 ? (
              Array.from(downstreamSet).map((s) => (
                <li key={s} style={{ marginBottom: 6 }}>
                  <code className="mono" style={{ fontWeight: 700 }}>{s}</code> — downstream of active fault path
                </li>
              ))
            ) : (
              <li>Diagnose or select an active fault to highlight inferred downstream dependencies.</li>
            )}
          </ul>
        </div>

        <div className="card">
          <div className="section-eyebrow">Honest Boundary</div>
          <div className="card-title" style={{ marginBottom: 10 }}>Unknown / Unmodeled Areas</div>
          <ul style={{ margin: 0, paddingLeft: 18 }}>
            <li style={{ marginBottom: 6 }}>External carrier/FedEx APIs and client-side retry queues (outside Phase 1).</li>
            <li style={{ marginBottom: 6 }}>Downstream ERP/warehouse consumers beyond processor SQLite persistence.</li>
            <li>Multi-tenant resource contention or container network policies.</li>
          </ul>
        </div>
      </div>
    </div>
  );
};
