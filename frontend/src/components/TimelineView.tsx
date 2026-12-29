import React from "react";
import type { TimelinePhaseItem } from "../types/tracewise";

interface TimelineViewProps {
  items: TimelinePhaseItem[];
}

export const TimelineView: React.FC<TimelineViewProps> = ({ items }) => {
  const badgeClass = (status: TimelinePhaseItem["status"]) => {
    if (status === "completed") return "badge-ok";
    if (status === "running") return "badge-info";
    if (status === "rejected") return "badge-warn";
    if (status === "failed") return "badge-err";
    return "badge-neutral";
  };

  return (
    <div className="card">
      <div className="card-header">
        <div>
          <div className="section-eyebrow">Session Execution Audit</div>
          <h3 className="card-title">End-to-End Diagnostic &amp; Verification Timeline (Phases 1–8)</h3>
        </div>
        <span className="kpi-sub">Reflects actual executed API steps in this session</span>
      </div>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Stage</th>
              <th>Status</th>
              <th>Reference ID</th>
              <th>Timestamp</th>
              <th>Observed Result</th>
            </tr>
          </thead>
          <tbody>
            {items.map((item) => (
              <tr key={item.phase}>
                <td style={{ fontWeight: 600 }}>{item.phase}</td>
                <td>
                  <span className={`badge ${badgeClass(item.status)}`}>
                    {item.status.toUpperCase()}
                  </span>
                </td>
                <td className="mono">{item.referenceId || "—"}</td>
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
  );
};
