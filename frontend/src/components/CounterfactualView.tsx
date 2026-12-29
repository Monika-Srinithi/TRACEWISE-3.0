import React, { useState } from "react";
import type { RehearsalReport } from "../types/tracewise";

interface CounterfactualViewProps {
  interventions: any[];
  rehearsal: RehearsalReport | null;
  diagnosedHypothesis: string;
  busy: boolean;
  error: string | null;
  onRehearse: (interventionId: string, params: Record<string, number>) => Promise<void>;
}

export const CounterfactualView: React.FC<CounterfactualViewProps> = ({
  interventions,
  rehearsal,
  diagnosedHypothesis,
  busy,
  error,
  onRehearse,
}) => {
  const [selectedInt, setSelectedInt] = useState("INT_MULTI_COMPONENT_FIX");
  const [spikeMs, setSpikeMs] = useState(160);

  const decisionBadge = (d: string) => {
    if (d === "REHEARSAL_APPROVED") return "badge-ok";
    if (d === "UNSAFE_INTERVENTION" || d === "INVALID_INTERVENTION") return "badge-err";
    return "badge-warn";
  };

  return (
    <div className="grid" style={{ gap: 18 }}>
      <div className="card card-hero">
        <div className="card-header">
          <div>
            <div className="section-eyebrow" style={{ color: "var(--amber-500)" }}>
              Matched-Seed CRN Simulation · Phase 8
            </div>
            <h3 className="card-title">Counterfactual Fix Rehearsal (Phase 8 — Isolated Twin Only)</h3>
            <div className="kpi-sub">
              Target Hypothesis: <strong className="mono">{diagnosedHypothesis || "None"}</strong> · Never executes live production remediation.
            </div>
          </div>
          <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
            <select
              className="select"
              value={selectedInt}
              onChange={(e) => setSelectedInt(e.target.value)}
            >
              {(interventions.length > 0
                ? interventions
                : [
                    { intervention_id: "INT_MULTI_COMPONENT_FIX" },
                    { intervention_id: "INT_INCREASE_BROKER_DRAIN" },
                    { intervention_id: "INT_AGGRESSIVE_BROKER_FLUSH" },
                    { intervention_id: "INT_NEGATIVE_CONTROL_NOOP" },
                  ]
              ).map((item) => (
                <option key={item.intervention_id} value={item.intervention_id}>
                  {item.intervention_id}
                </option>
              ))}
            </select>
            {selectedInt === "INT_AGGRESSIVE_BROKER_FLUSH" && (
              <input
                className="input"
                type="number"
                style={{ width: 110 }}
                value={spikeMs}
                onChange={(e) => setSpikeMs(Number(e.target.value))}
                title="downstream_latency_spike_ms"
              />
            )}
            <button
              className="btn btn-primary"
              disabled={busy}
              onClick={() =>
                onRehearse(
                  selectedInt,
                  selectedInt === "INT_AGGRESSIVE_BROKER_FLUSH"
                    ? { restore_fraction: 1.0, downstream_latency_spike_ms: spikeMs }
                    : {}
                )
              }
            >
              {busy ? "Simulating Twin…" : "Run Twin Rehearsal"}
            </button>
          </div>
        </div>
        {error && <div className="alert alert-err">{error}</div>}
      </div>

      {rehearsal && (
        <>
          <div className="card">
            <div className="card-header">
              <h3 className="card-title">Rehearsal Decision ({rehearsal.experiment_id})</h3>
              <span className={`badge ${decisionBadge(rehearsal.decision)}`}>{rehearsal.decision}</span>
            </div>

            <div className="alert alert-warn" style={{ marginBottom: 12 }}>
              <strong>Simulation Boundary Notice:</strong> {rehearsal.simulation_disclaimer}
            </div>

            <div className="alert alert-info" style={{ marginBottom: 12 }}>
              <strong>Rationale:</strong> {rehearsal.decision_rationale}
            </div>

            {rehearsal.counterfactual_result?.safety_assessment && (
              <div>
                <div className="kpi-label">
                  Safety Verdict:{" "}
                  <strong>{rehearsal.counterfactual_result.safety_assessment.verdict}</strong>
                </div>
                {rehearsal.counterfactual_result.safety_assessment.hard_violations.length > 0 && (
                  <div className="alert alert-err" style={{ marginTop: 8, marginBottom: 0 }}>
                    <strong>Hard Safety Violations:</strong>{" "}
                    {rehearsal.counterfactual_result.safety_assessment.hard_violations.join("; ")}
                  </div>
                )}
              </div>
            )}
          </div>

          {rehearsal.counterfactual_result && (
            <div className="card">
              <div className="card-header">
                <h3 className="card-title">Baseline vs. Counterfactual Twin Outcomes (Matched-Seed CRN)</h3>
                <span className="mono">
                  N = {rehearsal.counterfactual_result.baseline_outcome.n_repetitions} repetitions · Seed {rehearsal.seed}
                </span>
              </div>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Metric</th>
                      <th>Baseline Mean</th>
                      <th>Intervention Mean</th>
                      <th>Δ (95% CI)</th>
                      <th>Cohen&apos;s d</th>
                      <th>Outcome</th>
                    </tr>
                  </thead>
                  <tbody>
                    {rehearsal.counterfactual_result.metric_comparisons.map((m) => (
                      <tr key={m.metric}>
                        <td className="mono">{m.metric}</td>
                        <td className="mono">{m.baseline_mean.toFixed(4)}</td>
                        <td className="mono">{m.intervention_mean.toFixed(4)}</td>
                        <td className="mono">
                          {m.absolute_change >= 0 ? "+" : ""}
                          {m.absolute_change.toFixed(4)} [{m.ci95_low.toFixed(2)}, {m.ci95_high.toFixed(2)}]
                        </td>
                        <td className="mono">{m.cohens_d.toFixed(2)}</td>
                        <td>
                          {m.improved ? (
                            <span className="badge badge-ok">IMPROVED</span>
                          ) : m.regressed ? (
                            <span className="badge badge-err">REGRESSED</span>
                          ) : (
                            <span className="badge badge-neutral">NEUTRAL</span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
};
