import React from "react";
import type { VerificationReport } from "../types/tracewise";

interface EvidenceViewProps {
  verification: VerificationReport | null;
  tamperedCheck: { valid: boolean; findings: any[] } | null;
  busy: boolean;
  error: string | null;
  onRunVerification: () => Promise<void>;
  onTestTamperedManifest: () => Promise<void>;
}

export const EvidenceView: React.FC<EvidenceViewProps> = ({
  verification,
  tamperedCheck,
  busy,
  error,
  onRunVerification,
  onTestTamperedManifest,
}) => {
  const necBadge = (cls: string) => {
    if (cls === "NECESSARY") return "badge-ok";
    if (cls === "CONTRIBUTING") return "badge-info";
    if (cls === "CONTRADICTORY") return "badge-err";
    if (cls === "REDUNDANT" || cls === "IRRELEVANT") return "badge-neutral";
    return "badge-warn";
  };

  return (
    <div className="grid" style={{ gap: 18 }}>
      <div className="card">
        <div className="card-header">
          <div>
            <h3 className="card-title">Evidence Verification &amp; SHA-256 Commitments (Phase 7)</h3>
            <div className="kpi-sub">
              Verifies evidence IDs, source provenance, canonical SHA-256 hash chains, and leave-one-out necessity.
            </div>
          </div>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <button className="btn btn-primary" disabled={busy} onClick={onRunVerification}>
              {busy ? "Verifying…" : "Verify & Commit Evidence"}
            </button>
            <button className="btn" disabled={busy || !verification?.manifest} onClick={onTestTamperedManifest}>
              Test Tampered Manifest Rejection
            </button>
          </div>
        </div>
        {error && <div className="alert alert-err">{error}</div>}
        {tamperedCheck && (
          <div className={`alert ${tamperedCheck.valid ? "alert-warn" : "alert-ok"}`} style={{ marginBottom: 0 }}>
            <strong>Tamper Test Result:</strong> `verify-commitment` returned{" "}
            <code>valid={String(tamperedCheck.valid)}</code> — tampered manifest was{" "}
            {tamperedCheck.valid ? "unexpectedly accepted" : "successfully rejected"}.
          </div>
        )}
      </div>

      {verification && (
        <>
          <div className="card">
            <div className="card-header">
              <h3 className="card-title">Verification Gate Summary ({verification.investigation_id})</h3>
              <span
                className={`badge ${
                  verification.gate_decision === "VERIFIED_DIAGNOSIS" ? "badge-ok" : "badge-warn"
                }`}
              >
                {verification.gate_decision}
              </span>
            </div>
            <div className="grid grid-3" style={{ marginBottom: 12 }}>
              <div>
                <div className="kpi-label">Integrity &amp; ID Valid</div>
                <div className="mono" style={{ fontWeight: 700, marginTop: 4 }}>
                  int={String(verification.integrity_validation?.valid).toUpperCase()} · id={String(verification.id_validation?.valid).toUpperCase()}
                </div>
              </div>
              <div>
                <div className="kpi-label">Provenance Valid</div>
                <div className="mono" style={{ fontWeight: 700, marginTop: 4 }}>
                  {String(verification.provenance_validation?.all_valid ?? verification.provenance_validation?.valid ?? true).toUpperCase()}
                </div>
              </div>
              <div>
                <div className="kpi-label">SHA-256 Manifest Hash</div>
                <div className="mono" style={{ fontWeight: 700, marginTop: 4, wordBreak: "break-all" }}>
                  {verification.manifest?.manifest_hash || "Not committed"}
                </div>
              </div>
            </div>
            <div className="alert alert-info" style={{ marginBottom: 0 }}>
              <strong>Gate Rationale:</strong> {verification.decision_rationale}
            </div>
          </div>

          <div className="card">
            <div className="card-header">
              <h3 className="card-title">Leave-One-Out Evidence Necessity Classifications</h3>
              <span className="mono">
                Leading: {verification.necessity_analysis?.leading_hypothesis || "—"}
              </span>
            </div>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Evidence ID</th>
                    <th>Target Feature</th>
                    <th>Necessity Class</th>
                    <th>Posterior Δ</th>
                    <th>TVD</th>
                  </tr>
                </thead>
                <tbody>
                  {(verification.necessity_analysis?.items || []).map((item) => (
                    <tr key={item.evidence_id}>
                      <td className="mono">{item.evidence_id}</td>
                      <td className="mono">{item.target_feature_name}</td>
                      <td>
                        <span className={`badge ${necBadge(item.necessity_class)}`}>
                          {item.necessity_class}
                        </span>
                      </td>
                      <td className="mono">{Number(item.top_prob_delta ?? 0).toFixed(4)}</td>
                      <td className="mono">{Number(item.total_variation_distance ?? 0).toFixed(4)}</td>
                    </tr>
                  ))}
                  {(verification.necessity_analysis?.items || []).length === 0 && (
                    <tr>
                      <td colSpan={5} style={{ color: "var(--navy-400)" }}>
                        No necessity items computed for this verification run.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  );
};
