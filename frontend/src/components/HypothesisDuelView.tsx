import React, { useState } from "react";
import { Scale } from "lucide-react";
import { api } from "../api/client";
import type {
  DiagnosisResponse,
  TelemetrySample,
  VerifiedDiagnosisResponse,
} from "../types/tracewise";

interface HypothesisDuelViewProps {
  capturedSamples: TelemetrySample[];
  sampleSourceLabel: string;
  diagnosis: DiagnosisResponse | null;
  verified: VerifiedDiagnosisResponse | null;
}

export const HypothesisDuelView: React.FC<HypothesisDuelViewProps> = ({
  capturedSamples,
  sampleSourceLabel,
  diagnosis,
  verified,
}) => {
  const [nextQueries, setNextQueries] = useState<any[]>([]);
  const [execObs, setExecObs] = useState<any | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadPlan = async () => {
    if (!capturedSamples.length) return;
    setBusy(true);
    setError(null);
    try {
      const plan = await api.planInvestigationQueries(capturedSamples);
      setNextQueries(plan);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const executeNextQuery = async (queryId: string) => {
    setBusy(true);
    setError(null);
    try {
      const obs = await api.executeQuery(queryId);
      setExecObs(obs);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const scoreByHyp: Record<string, { nonconformity_score: number; conformal_p_value: number; included_in_set: boolean }> = {};
  (verified?.conformal_scores || []).forEach((s) => {
    scoreByHyp[s.hypothesis_id] = s;
  });

  const topCompeting = (diagnosis?.posteriors || []).slice(0, 6);
  const evReport = diagnosis?.evidence_report;

  return (
    <div className="grid" style={{ gap: 18 }}>
      <div className="card card-hero">
        <div className="card-header">
          <div>
            <div className="section-eyebrow" style={{ color: "var(--amber-500)" }}>
              Competing Fault Evaluation · Phases 4–6
            </div>
            <h3 className="card-title" style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <Scale size={18} /> Hypothesis Duel (Phases 4–6 Live Evidence Comparison)
            </h3>
            <div className="kpi-sub">
              Source: <strong>{sampleSourceLabel}</strong> · Uses actual Bayesian posteriors, conformal p-values, and Phase 6 EIG planner (no fabricated reasoning).
            </div>
          </div>
          <button className="btn btn-primary" disabled={busy || !capturedSamples.length} onClick={loadPlan}>
            {busy ? "Planning…" : "Compute Next-Best Read-Only Query"}
          </button>
        </div>
        {error && <div className="alert alert-err">{error}</div>}
        {!diagnosis && (
          <div className="alert alert-info" style={{ marginBottom: 0 }}>
            Run diagnosis first on the <strong>Diagnostic Intelligence</strong> tab (live telemetry or fixture) to populate competing hypotheses.
          </div>
        )}
      </div>

      {diagnosis && (
        <>
          <div className="card">
            <div className="card-header">
              <h3 className="card-title">Competing Hypotheses — Bayesian vs. Conformal Gate</h3>
              <span className="badge badge-neutral">{verified?.decision_status || "NO_PHASE5_RUN"}</span>
            </div>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Rank</th>
                    <th>Hypothesis</th>
                    <th>Bayesian Posterior</th>
                    <th>Mahalanobis d</th>
                    <th>Conformal p-value</th>
                    <th>In Prediction Set?</th>
                  </tr>
                </thead>
                <tbody>
                  {topCompeting.map((p) => {
                    const cs = scoreByHyp[p.hypothesis_id];
                    return (
                      <tr key={p.hypothesis_id} className={cs?.included_in_set ? "row-highlight" : undefined}>
                        <td className="mono">#{p.rank}</td>
                        <td className="mono"><strong>{p.hypothesis_id}</strong></td>
                        <td style={{ minWidth: 160 }}>
                          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                            <div className="bar-track" style={{ flex: 1 }}>
                              <div className="bar-fill" style={{ width: `${Math.min(100, p.posterior_probability * 100)}%` }} />
                            </div>
                            <span className="mono">{(p.posterior_probability * 100).toFixed(2)}%</span>
                          </div>
                        </td>
                        <td className="mono">{cs ? cs.nonconformity_score.toFixed(3) : "—"}</td>
                        <td className="mono">{cs ? cs.conformal_p_value.toFixed(4) : "—"}</td>
                        <td>
                          {cs ? (
                            <span className={`badge ${cs.included_in_set ? "badge-ok" : "badge-err"}`}>
                              {cs.included_in_set ? "COMPATIBLE" : "REJECTED"}
                            </span>
                          ) : (
                            <span className="badge badge-neutral">N/A</span>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>

          <div className="grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: 16 }}>
            <div className="card">
              <div className="kpi-label">Supporting Observations (Phase 4)</div>
              <ul>
                {(evReport?.supporting_features || []).length > 0
                  ? evReport!.supporting_features!.map((f, i) => (
                      <li key={i} className="mono" style={{ fontSize: 12 }}>
                        {f.feature}: {f.observed_value ?? f.value} (z={Number(f.z_score ?? 0).toFixed(2)})
                      </li>
                    ))
                  : <li>None specifically flagged in current snapshot.</li>}
              </ul>
            </div>
            <div className="card">
              <div className="kpi-label">Contradicting Observations (Phase 4)</div>
              <ul>
                {(evReport?.contradicting_features || []).length > 0
                  ? evReport!.contradicting_features!.map((f, i) => (
                      <li key={i} className="mono" style={{ fontSize: 12 }}>
                        {f.feature}: {f.observed_value ?? f.value} (z={Number(f.z_score ?? 0).toFixed(2)})
                      </li>
                    ))
                  : <li>No contradicting observations established.</li>}
              </ul>
            </div>
            <div className="card">
              <div className="kpi-label">Missing Evidence Features</div>
              <ul>
                {(evReport?.missing_features || []).length > 0
                  ? evReport!.missing_features!.map((m, i) => <li key={i} className="mono">{m}</li>)
                  : <li>All 10 twin features observed (100% coverage).</li>}
              </ul>
            </div>
          </div>
        </>
      )}

      {nextQueries.length > 0 && (
        <div className="card">
          <h3 className="card-title" style={{ marginBottom: 10 }}>Next-Best Read-Only Investigation Queries (Phase 6 EIG)</h3>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Query ID</th>
                  <th>Expected IG (nats)</th>
                  <th>Cost</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {nextQueries.slice(0, 5).map((q, i) => (
                  <tr key={i}>
                    <td className="mono">{q.query_id}</td>
                    <td className="mono">{Number(q.expected_information_gain ?? q.expected_ig ?? 0).toFixed(4)}</td>
                    <td className="mono">{q.expected_cost ?? q.cost ?? "—"}</td>
                    <td>
                      <button className="btn" disabled={busy} onClick={() => executeNextQuery(q.query_id)}>
                        Execute RO Query
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {execObs && (
            <div className="alert alert-ok" style={{ marginTop: 12, marginBottom: 0 }}>
              <strong>Live RO Observation ({execObs.query_id}):</strong> value=
              <span className="mono">{String(execObs.value)}</span> · source=
              <span className="mono">{execObs.source_id}</span>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
