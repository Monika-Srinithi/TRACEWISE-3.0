import React, { useState } from "react";
import { RotateCcw, Swords } from "lucide-react";
import { api } from "../api/client";
import type { RollbackReadinessReport, TournamentResult } from "../types/tracewise";

const HYPOTHESES = [
  "broker_backlog",
  "producer_slowdown",
  "consumer_slowdown",
  "schema_corruption",
  "processor_slowdown",
  "PAIR::consumer_slowdown+schema_corruption",
  "PAIR::broker_backlog+consumer_slowdown",
  "PAIR::broker_backlog+processor_slowdown",
  "PAIR::broker_backlog+producer_slowdown",
  "PAIR::broker_backlog+schema_corruption",
  "UNKNOWN::out_of_model_demo",
];

export const ArenaView: React.FC = () => {
  const [hypothesis, setHypothesis] = useState("broker_backlog");
  const [seed, setSeed] = useState(8801);
  const [nReps, setNReps] = useState(10);
  const [residualSpike, setResidualSpike] = useState(0);
  const [tournament, setTournament] = useState<TournamentResult | null>(null);
  const [rollback, setRollback] = useState<RollbackReadinessReport | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const runArena = async () => {
    setBusy(true);
    setError(null);
    try {
      const isUnknown = hypothesis.startsWith("UNKNOWN::");
      const tRes = await api.runTournament({
        scenario_hypothesis: hypothesis,
        diagnosis_status: isUnknown ? "UNKNOWN_OR_OUT_OF_MODEL" : "ACCEPTED_KNOWN_DIAGNOSIS",
        evidence_gate_decision: isUnknown ? "UNKNOWN_OR_OUT_OF_MODEL" : "VERIFIED_DIAGNOSIS",
        manifest_verified: !isUnknown,
        seed,
        n_repetitions: nReps,
      });
      setTournament(tRes);
      if (tRes.selected_intervention_id) {
        const rbRes = await api.simulateRollback({
          scenario_hypothesis: hypothesis,
          intervention_id: tRes.selected_intervention_id,
          parameters: tRes.selected_parameters,
          seed,
          n_repetitions: nReps,
          residual_spike_ms: residualSpike,
        });
        setRollback(rbRes);
      } else {
        setRollback(null);
      }
    } catch (err: any) {
      setError(`Remediation Arena (:8020) error: ${err.message}`);
    } finally {
      setBusy(false);
    }
  };

  const simulateCandidateRollback = async (intId: string, params: Record<string, number>) => {
    setBusy(true);
    setError(null);
    try {
      const rbRes = await api.simulateRollback({
        scenario_hypothesis: hypothesis,
        intervention_id: intId,
        parameters: params,
        seed,
        n_repetitions: nReps,
        residual_spike_ms: residualSpike,
      });
      setRollback(rbRes);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const rbBadge = (s: string) => {
    if (s === "ROLLBACK_VERIFIED_IN_SIMULATION") return "badge-ok";
    if (s === "ROLLBACK_FAILED") return "badge-err";
    return "badge-warn";
  };

  return (
    <div className="grid" style={{ gap: 18 }}>
      <div className="card card-hero">
        <div className="card-header" style={{ marginBottom: 0 }}>
          <div>
            <div className="section-eyebrow" style={{ color: "var(--amber-500)" }}>
              Differentiating Engine · Phase 8 + Phase 9
            </div>
            <h3 className="card-title" style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 16 }}>
              <Swords size={18} /> TRACEWISE Remediation Assurance Arena
            </h3>
            <div className="kpi-sub">
              Matched-seed CRN Tournament · Pareto trade-offs · Hard safety veto · Simulated Rollback Readiness (NOT_EXECUTED)
            </div>
          </div>
          {tournament && (
            <span className={`badge ${tournament.status === "RECOMMENDATION_SELECTED" ? "badge-ok" : "badge-err"}`}>
              {tournament.status}
            </span>
          )}
        </div>
        <div className="toolbar-row">
          <div className="field-group" style={{ flex: "1 1 250px", maxWidth: 340 }}>
            <span className="field-label">Hypothesis Scenario</span>
            <select className="select" value={hypothesis} onChange={(e) => setHypothesis(e.target.value)}>
              {HYPOTHESES.map((h) => (
                <option key={h} value={h}>{h}</option>
              ))}
            </select>
          </div>
          <div className="field-group">
            <span className="field-label">CRN Seed</span>
            <input className="input" type="number" style={{ width: 98 }} value={seed} onChange={(e) => setSeed(Number(e.target.value))} title="CRN base seed" />
          </div>
          <div className="field-group">
            <span className="field-label">Reps (N)</span>
            <input className="input" type="number" style={{ width: 78 }} min={2} max={50} value={nReps} onChange={(e) => setNReps(Number(e.target.value))} title="Repetitions" />
          </div>
          <div className="field-group">
            <span className="field-label">Rollback Spike (ms)</span>
            <input className="input" type="number" style={{ width: 118 }} value={residualSpike} onChange={(e) => setResidualSpike(Number(e.target.value))} title="Residual rollback spike (ms)" />
          </div>
          <button className="btn btn-primary" style={{ marginLeft: "auto" }} disabled={busy} onClick={runArena}>
            {busy ? "Running CRN Arena…" : "Run Tournament + Rollback"}
          </button>
        </div>
        {error && <div className="alert alert-err" style={{ marginTop: 12, marginBottom: 0 }}>{error}</div>}
        <div className="kpi-sub" style={{ marginTop: 8 }}>
          Set Rollback Spike to <code>0</code> for normal restoration check, or <code>&gt;50</code> to simulate <code>ROLLBACK_FAILED</code>.
        </div>
      </div>

      {tournament && (
        <div className="card">
          <div className="card-header">
            <div>
              <h3 className="card-title">Tournament Results — {tournament.scenario_hypothesis}</h3>
              <div className="kpi-sub mono">
                {tournament.simulation_version} · Seed {tournament.seed} · N={tournament.n_repetitions} matched CRN reps
              </div>
            </div>
            <span className={`badge ${tournament.status === "RECOMMENDATION_SELECTED" ? "badge-ok" : "badge-err"}`}>
              {tournament.status}
            </span>
          </div>

          <div className="alert alert-warn" style={{ marginBottom: 12 }}>
            <strong>Simulation Boundary:</strong> {tournament.simulation_disclaimer}
          </div>
          <div className="alert alert-info" style={{ marginBottom: 12 }}>
            <strong>Pareto Trade-Off &amp; Selection Policy:</strong> {tournament.rationale}{" "}
            {tournament.pareto_frontier_keys.length > 1 && (
              <span>
                <strong>Note:</strong> All {tournament.pareto_frontier_keys.length} Pareto-optimal candidates represent valid non-dominated trade-offs (e.g., higher benefit vs. lower risk/uncertainty). None is universally mathematically superior — final selection requires human review under the stated deterministic policy ({tournament.selection_method}).
              </span>
            )}
          </div>

          {tournament.candidates.length > 0 && (
            <>
              {/* Strict Navy, Amber & Cream Pareto Trade-Off Scatter Plot */}
              <div
                className="card-inset"
                style={{ marginBottom: 14, display: "flex", flexDirection: "column", gap: 8 }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8 }}>
                  <span className="kpi-label">Pareto Trade-Off Map (Expected Benefit vs. Side-Effect Risk)</span>
                  <span className="kpi-sub" style={{ marginTop: 0 }}>
                    Bubble size = CI uncertainty · Solid Amber = Policy Default · Outlined Amber = Pareto Optimal · Deep Navy = Vetoed/Rejected
                  </span>
                </div>
                {(() => {
                  const maxB = Math.max(...tournament.candidates.map((c) => c.expected_benefit), 0.1) * 1.15;
                  const maxR = Math.max(...tournament.candidates.map((c) => c.max_side_effect_risk), 0.5) * 1.15;
                  const W = 720, H = 196, PL = 52, PR = 36, PT = 22, PB = 34;
                  const xOf = (b: number) => PL + (b / maxB) * (W - PL - PR);
                  const yOf = (r: number) => H - PB - (r / maxR) * (H - PT - PB);
                  return (
                    <svg viewBox={`0 0 ${W} ${H}`} style={{ width: "100%", maxWidth: 800, display: "block", margin: "0 auto" }}>
                      <line x1={PL} y1={H - PB} x2={W - PR} y2={H - PB} stroke="#16284C" strokeWidth="1.2" />
                      <line x1={PL} y1={PT} x2={PL} y2={H - PB} stroke="#16284C" strokeWidth="1.2" />
                      {maxR >= 1.0 && (
                        <>
                          <line x1={PL} y1={yOf(1.0)} x2={W - PR} y2={yOf(1.0)} stroke="#C47F0F" strokeWidth="1" strokeDasharray="4 4" />
                          <text x={W - PR} y={yOf(1.0) - 5} fontSize="9.5" fill="#8F5B04" textAnchor="end" fontWeight="600">Safety Envelope Limit (1.0)</text>
                        </>
                      )}
                      <text x={(PL + W - PR) / 2} y={H - 8} fontSize="10" fill="#16284C" textAnchor="middle" fontWeight="700">
                        Expected Benefit (higher is better →)
                      </text>
                      <text x={16} y={(PT + H - PB) / 2} fontSize="10" fill="#16284C" textAnchor="middle" fontWeight="700" transform={`rotate(-90 16 ${(PT + H - PB) / 2})`}>
                        Risk (lower ↑)
                      </text>
                      {tournament.candidates.map((c) => {
                        const isWin = c.candidate_key === tournament.selected_candidate_key;
                        const cx = xOf(Math.max(0, c.expected_benefit));
                        const cy = yOf(Math.max(0, c.max_side_effect_risk));
                        const rad = Math.max(6, Math.min(18, 6 + c.uncertainty_width * 28));
                        const anchor = cx < PL + 95 ? "start" : cx > W - PR - 95 ? "end" : "middle";
                        const labelX = anchor === "start" ? cx + 2 : anchor === "end" ? cx - 2 : cx;
                        return (
                          <g key={c.candidate_key}>
                            <circle
                              cx={cx}
                              cy={cy}
                              r={rad}
                              fill={isWin ? "#FFB547" : c.pareto_optimal ? "#FBEBD0" : "#0C1830"}
                              fillOpacity={c.eligible ? 0.92 : 0.85}
                              stroke={c.vetoed_by_safety ? "#FFB547" : c.pareto_optimal ? "#C47F0F" : "#63789F"}
                              strokeWidth={isWin ? 2.5 : 1.8}
                            />
                            <text x={labelX} y={cy - rad - 5} fontSize="9.2" fill="#16284C" textAnchor={anchor} fontWeight="600">
                              {c.candidate_key.replace("INT_", "").replace("INCREASE_", "")}
                            </text>
                          </g>
                        );
                      })}
                    </svg>
                  );
                })()}
              </div>

              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Candidate</th>
                      <th>Benefit</th>
                      <th>Side-Effect Risk</th>
                      <th>Uncertainty (CI)</th>
                      <th>Cost</th>
                      <th>Safety</th>
                      <th>Status</th>
                      <th>Rollback</th>
                    </tr>
                  </thead>
                  <tbody>
                    {tournament.candidates.map((c) => {
                      const isWinner = c.candidate_key === tournament.selected_candidate_key;
                      return (
                        <tr key={c.candidate_key} className={isWinner ? "row-highlight" : undefined}>
                        <td className="mono">
                          <strong>{c.candidate_key}</strong>
                          {isWinner && <span className="badge badge-ok" style={{ marginLeft: 6 }}>POLICY DEFAULT</span>}
                          {!isWinner && c.pareto_optimal && <span className="badge badge-info" style={{ marginLeft: 6 }}>PARETO OPTIMAL</span>}
                          {c.rejection_reason && (
                            <div className="kpi-sub" style={{ maxWidth: 260, whiteSpace: "normal" }}>{c.rejection_reason}</div>
                          )}
                        </td>
                        <td className="mono">{c.expected_benefit.toFixed(4)}</td>
                        <td className="mono">{c.max_side_effect_risk.toFixed(4)}</td>
                        <td className="mono">{c.uncertainty_width.toFixed(4)}</td>
                        <td className="mono">{c.resource_cost.toFixed(1)}</td>
                        <td>
                          <span className={`badge ${c.vetoed_by_safety ? "badge-err" : "badge-ok"}`}>
                            {c.vetoed_by_safety ? "VETO" : c.safety_verdict}
                          </span>
                        </td>
                        <td>
                          <span className={`badge ${c.eligible ? "badge-ok" : "badge-err"}`}>
                            {c.rehearsal_decision}
                          </span>
                        </td>
                        <td>
                          <button className="btn" disabled={busy} onClick={() => simulateCandidateRollback(c.intervention_id, c.parameters)}>
                            <RotateCcw size={12} /> Test
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            </>
          )}
        </div>
      )}

      {rollback && (
        <div className="card">
          <div className="card-header">
            <div>
              <h3 className="card-title">Rollback Readiness — {rollback.intervention_id || "PLAN_ONLY"}</h3>
              <div className="kpi-sub mono">
                Scenario: {rollback.scenario_hypothesis} · Seed {rollback.seed ?? "n/a"} · N={rollback.n_repetitions ?? "n/a"}
              </div>
            </div>
            <span className={`badge ${rbBadge(rollback.status)}`}>{rollback.status}</span>
          </div>

          <div className="alert alert-warn" style={{ marginBottom: 12 }}>
            <strong>Honesty Notice:</strong> {rollback.simulation_disclaimer}
          </div>

          {rollback.failure_reasons.length > 0 && (
            <div className="alert alert-err" style={{ marginBottom: 12 }}>
              <strong>Rollback Failure Reasons:</strong> {rollback.failure_reasons.join("; ")}
            </div>
          )}

          <div className="grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: 14 }}>
            <div>
              <div className="kpi-label">Required Pre-Intervention State</div>
              <ul>{rollback.required_pre_intervention_state.map((x, i) => <li key={i}>{x}</li>)}</ul>
              <div className="kpi-label">Rollback Trigger Conditions</div>
              <ul>{rollback.rollback_trigger_conditions.map((x, i) => <li key={i}>{x}</li>)}</ul>
            </div>
            <div>
              <div className="kpi-label">Simulated Restoration Steps</div>
              <ul>{rollback.simulated_restoration_steps.map((x, i) => <li key={i}>{x}</li>)}</ul>
              <div className="kpi-label">Recovery Validation Checks</div>
              <ul>{rollback.recovery_validation_checks.map((x, i) => <li key={i}>{x}</li>)}</ul>
            </div>
            <div>
              <div className="kpi-label">Remaining Uncertainty</div>
              <ul>{rollback.remaining_uncertainty.map((x, i) => <li key={i}>{x}</li>)}</ul>
              <div className="kpi-label">Residual Metric Deviation (Post-Rollback − Baseline)</div>
              <div className="mono" style={{ fontSize: 12 }}>
                {Object.entries(rollback.residual_deviation_by_metric).map(([k, v]) => (
                  <div key={k}>{k}: {v >= 0 ? "+" : ""}{v}</div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
