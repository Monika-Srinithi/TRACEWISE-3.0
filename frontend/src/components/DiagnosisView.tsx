import React from "react";
import type {
  DiagnosisResponse,
  TelemetrySample,
  VerifiedDiagnosisResponse,
} from "../types/tracewise";

interface DiagnosisViewProps {
  capturedSamples: TelemetrySample[];
  sampleSourceLabel: string;
  diagnosis: DiagnosisResponse | null;
  verified: VerifiedDiagnosisResponse | null;
  busy: boolean;
  error: string | null;
  onCaptureAndDiagnoseLive: () => Promise<void>;
  onRunFixtureSample: (kind: "known" | "unknown") => Promise<void>;
}

export const DiagnosisView: React.FC<DiagnosisViewProps> = ({
  capturedSamples,
  sampleSourceLabel,
  diagnosis,
  verified,
  busy,
  error,
  onCaptureAndDiagnoseLive,
  onRunFixtureSample,
}) => {
  const statusBadge = (status: string) => {
    if (status === "ACCEPTED_KNOWN_DIAGNOSIS") return "badge-ok";
    if (status === "AMBIGUOUS_DIAGNOSIS") return "badge-warn";
    if (status === "UNKNOWN_OR_OUT_OF_MODEL") return "badge-purple";
    return "badge-err";
  };

  return (
    <div className="grid" style={{ gap: 18 }}>
      <div className="card card-hero">
        <div className="card-header">
          <div>
            <div className="section-eyebrow" style={{ color: "var(--amber-500)" }}>
              Bayesian &amp; Conformal Gate · Phases 3–5
            </div>
            <h3 className="card-title">Diagnostic Intelligence (Phases 3–5)</h3>
            <div className="kpi-sub">
              Current Input Source: <strong>{sampleSourceLabel}</strong> ({capturedSamples.length} samples)
            </div>
          </div>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <button className="btn btn-primary" disabled={busy} onClick={onCaptureAndDiagnoseLive}>
              {busy ? "Capturing 3 Live Samples…" : "Capture Live Telemetry & Diagnose"}
            </button>
            <button className="btn" disabled={busy} onClick={() => onRunFixtureSample("known")}>
              Load Known Fixture
            </button>
            <button className="btn" disabled={busy} onClick={() => onRunFixtureSample("unknown")}>
              Load Unknown Fault Fixture
            </button>
          </div>
        </div>
        {error && <div className="alert alert-err">{error}</div>}
        {sampleSourceLabel.includes("FIXTURE") && (
          <div className="alert alert-warn" style={{ marginBottom: 0 }}>
            <strong>Evaluation Fixture Mode:</strong> Input samples are synthetic/replayed fixture payloads clearly
            separated from live Phase 1 platform telemetry.
          </div>
        )}
      </div>

      {verified && (
        <div className="card">
          <div className="card-header">
            <h3 className="card-title">Conformal Abstention &amp; Gate Decision (Phase 5)</h3>
            <span className={`badge ${statusBadge(verified.decision_status)}`}>{verified.decision_status}</span>
          </div>
          <div className="grid grid-4" style={{ marginBottom: 14 }}>
            <div>
              <div className="kpi-label">Accepted Hypothesis</div>
              <div className="mono" style={{ fontWeight: 700, marginTop: 4 }}>
                {verified.accepted_hypothesis || "ABSTAINED (None)"}
              </div>
            </div>
            <div>
              <div className="kpi-label">Prediction Set ({verified.prediction_set_type})</div>
              <div className="mono" style={{ fontWeight: 700, marginTop: 4, wordBreak: "break-word" }}>
                {verified.prediction_set.length > 0 ? verified.prediction_set.join(", ") : "∅ (Empty Set)"}
              </div>
            </div>
            <div>
              <div className="kpi-label">Significance Level (α)</div>
              <div className="mono" style={{ fontWeight: 700, marginTop: 4 }}>{verified.significance_level}</div>
            </div>
            <div>
              <div className="kpi-label">Observation Coverage</div>
              <div className="mono" style={{ fontWeight: 700, marginTop: 4 }}>
                {(verified.observation_coverage * 100).toFixed(1)}% ({verified.evidence_quality})
              </div>
            </div>
          </div>
          <div className="alert alert-info" style={{ marginBottom: 0 }}>
            <strong>Gate Rationale:</strong> {verified.explanation}
          </div>
        </div>
      )}

      {diagnosis && (
        <div className="grid grid-2">
          <div className="card">
            <div className="card-header">
              <h3 className="card-title">Bayesian Hypothesis Rankings (Phase 4)</h3>
              <span className="mono">{diagnosis.model_version}</span>
            </div>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Rank</th>
                    <th>Hypothesis</th>
                    <th>Posterior</th>
                    <th>Log-Likelihood</th>
                  </tr>
                </thead>
                <tbody>
                  {diagnosis.posteriors.slice(0, 8).map((p) => (
                    <tr key={p.hypothesis_id}>
                      <td className="mono">#{p.rank}</td>
                      <td className="mono">{p.hypothesis_id}</td>
                      <td style={{ minWidth: 140 }}>
                        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                          <div className="bar-track" style={{ flex: 1 }}>
                            <div
                              className="bar-fill"
                              style={{ width: `${Math.min(100, p.posterior_probability * 100)}%` }}
                            />
                          </div>
                          <span className="mono">{(p.posterior_probability * 100).toFixed(1)}%</span>
                        </div>
                      </td>
                      <td className="mono">{p.log_likelihood.toFixed(2)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="card">
            <div className="card-header">
              <h3 className="card-title">Learned Twin Feature Vector (Phase 3)</h3>
              <span className="mono">Coverage: {((diagnosis.feature_vector?.coverage ?? 0) * 100).toFixed(0)}%</span>
            </div>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Feature</th>
                    <th>Observed Value</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(diagnosis.feature_vector?.values || {}).map(([feat, val]) => (
                    <tr key={feat}>
                      <td className="mono">{feat}</td>
                      <td className="mono">
                        {val === null ? <span className="badge badge-warn">MISSING</span> : Number(val).toFixed(4)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
