import React, { useCallback, useEffect, useState } from "react";
import { RefreshCw, ShieldAlert, ShieldCheck } from "lucide-react";
import { api } from "../api/client";
import type { ApprovalAuditEntry, ApprovalPackage, PassportVerificationResult } from "../types/tracewise";

export const ApprovalPackageView: React.FC = () => {
  const [packages, setPackages] = useState<ApprovalPackage[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [audit, setAudit] = useState<ApprovalAuditEntry[]>([]);
  const [approverId, setApproverId] = useState("operator-01");
  const [approverRole, setApproverRole] = useState("SRE Lead");
  const [rationale, setRationale] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [passportCheck, setPassportCheck] = useState<PassportVerificationResult | null>(null);

  const loadPackages = useCallback(async () => {
    try {
      const list = await api.listApprovalPackages(50);
      setPackages(list);
      setError(null);
      if (list.length > 0 && !selectedId) {
        setSelectedId(list[0].package_id);
      }
    } catch (err: any) {
      setError(`Remediation service (:8020) unreachable: ${err.message}`);
    }
  }, [selectedId]);

  const loadAudit = useCallback(async (pkgId: string) => {
    try {
      const entries = await api.getApprovalAudit(pkgId);
      setAudit(entries);
    } catch {
      setAudit([]);
    }
  }, []);

  useEffect(() => {
    loadPackages();
  }, [loadPackages]);

  useEffect(() => {
    setPassportCheck(null);
    if (selectedId) {
      loadAudit(selectedId);
    } else {
      setAudit([]);
    }
  }, [selectedId, loadAudit]);

  const selected = packages.find((p) => p.package_id === selectedId) || null;

  const statusBadge = (status: string) => {
    if (status === "APPROVED_NOT_EXECUTED") return "badge-ok";
    if (status === "PENDING_HUMAN_APPROVAL") return "badge-warn";
    if (status === "BLOCKED_INELIGIBLE" || status === "REJECTED" || status === "INCOMPLETE_PACKAGE") {
      return "badge-err";
    }
    return "badge-neutral";
  };

  const handleDecision = async (decision: "APPROVE" | "REJECT" | "REQUEST_MODIFICATIONS") => {
    if (!selected) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const updated = await api.submitApprovalDecision(selected.package_id, {
        approver_id: approverId.trim() || "operator-01",
        approver_role: approverRole.trim() || "Human Operator",
        decision,
        rationale: rationale.trim() || undefined,
        expected_passport_hash: selected.passport_hash || undefined,
      });
      setPackages((prev) => prev.map((p) => (p.package_id === updated.package_id ? updated : p)));
      setRationale("");
      setNotice(
        `Recorded ${decision} for ${updated.package_id}. Approval status: ${updated.approval_status}. Execution status remains NOT_EXECUTED.`
      );
      await loadAudit(updated.package_id);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleVerifyPassport = async () => {
    if (!selected) return;
    setBusy(true);
    setError(null);
    try {
      const res = await api.verifyPassport(selected.package_id);
      setPassportCheck(res);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const canApprove =
    selected &&
    (selected.approval_status === "PENDING_HUMAN_APPROVAL" ||
      selected.approval_status === "MODIFICATIONS_REQUESTED");

  const canReview =
    selected &&
    selected.approval_status !== "APPROVED_NOT_EXECUTED" &&
    selected.approval_status !== "REJECTED";

  return (
    <div className="grid" style={{ gap: 18 }}>
      <div className="alert alert-warn" style={{ margin: 0, display: "flex", alignItems: "center", gap: 10 }}>
        <ShieldAlert size={18} />
        <div>
          <strong>Level 02 Human Approval Gate (Phase 9 — Port 8020):</strong> Approval authorizes the{" "}
          <em>recommendation package only</em>. No remediation is executed, no service is restarted, and{" "}
          <span className="mono">execution_status</span> permanently remains <strong>NOT_EXECUTED</strong>.
        </div>
      </div>

      <div className="card">
        <div className="card-header">
          <div>
            <h3 className="card-title">Remediation Approval Packages ({packages.length})</h3>
            <div className="kpi-sub">
              Generated strictly downstream of Phase 5, Phase 7, and Phase 8 authoritative gates.
            </div>
          </div>
          <button className="btn" onClick={loadPackages}>
            <RefreshCw size={14} /> Refresh Packages
          </button>
        </div>

        {error && <div className="alert alert-err">{error}</div>}
        {notice && <div className="alert alert-ok">{notice}</div>}

        {packages.length === 0 ? (
          <div className="kpi-sub">
            No approval packages persisted yet. Run a Live Agentic Workflow (or call{" "}
            <code className="mono">POST /api/remediation/packages/generate</code>) to generate one.
          </div>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Package ID</th>
                  <th>Experiment</th>
                  <th>Verified Root Cause</th>
                  <th>Intervention</th>
                  <th>Approval Status</th>
                  <th>Execution</th>
                </tr>
              </thead>
              <tbody>
                {packages.map((pkg) => (
                  <tr
                    key={pkg.package_id}
                    onClick={() => setSelectedId(pkg.package_id)}
                    className={pkg.package_id === selectedId ? "row-selected" : undefined}
                    style={{ cursor: "pointer" }}
                  >
                    <td className="mono">{pkg.package_id}</td>
                    <td className="mono">{pkg.experiment_id}</td>
                    <td className="mono">{pkg.verified_root_cause || "BLOCKED / NONE"}</td>
                    <td className="mono">{pkg.recommended_intervention?.intervention_id || "NONE"}</td>
                    <td>
                      <span className={`badge ${statusBadge(pkg.approval_status)}`}>
                        {pkg.approval_status}
                      </span>
                    </td>
                    <td>
                      <span className="badge badge-neutral">{pkg.execution_status}</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {selected && (
        <>
          <div className="card">
            <div className="card-header">
              <div>
                <h3 className="card-title">Package {selected.package_id}</h3>
                <div className="kpi-sub mono">
                  Experiment: {selected.experiment_id} · Created: {selected.created_at}
                </div>
              </div>
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                <span className={`badge ${statusBadge(selected.approval_status)}`}>
                  {selected.approval_status}
                </span>
                <span className="badge badge-neutral">EXECUTION: {selected.execution_status}</span>
              </div>
            </div>

            <div className="alert alert-info" style={{ marginBottom: 12 }}>
              <strong>Incident Summary:</strong> {selected.incident_summary}
            </div>

            {selected.eligibility_reasons.length > 0 && (
              <div className="alert alert-err" style={{ marginBottom: 12 }}>
                <strong>Gate Block / Incompleteness Reasons:</strong>
                <ul style={{ margin: "6px 0 0 18px" }}>
                  {selected.eligibility_reasons.map((r, i) => (
                    <li key={i}>{r}</li>
                  ))}
                </ul>
              </div>
            )}

            {selected.recommended_intervention?.catalogue_discrepancy_note && (
              <div className="alert alert-warn" style={{ marginBottom: 12 }}>
                <strong>Catalogue Discrepancy Note:</strong>{" "}
                {selected.recommended_intervention.catalogue_discrepancy_note}
              </div>
            )}

            <div className="grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: 12 }}>
              <div className="card-inset">
                <div className="kpi-label">Authoritative Diagnosis &amp; Evidence</div>
                <div style={{ marginTop: 6 }}>
                  <div>Root Cause: <strong className="mono">{selected.verified_root_cause || "None"}</strong></div>
                  <div>Phase 5 Status: <span className="mono">{selected.diagnosis_status}</span></div>
                  <div>Bayesian Posterior: <span className="mono">{selected.bayesian_posterior.toFixed(4)}</span></div>
                  <div>Phase 7 Gate: <span className="mono">{selected.provenance_and_integrity.evidence_gate_decision}</span></div>
                  <div>Manifest Verified: <strong>{selected.provenance_and_integrity.manifest_verified ? "YES" : "NO"}</strong></div>
                  <div className="mono" style={{ fontSize: 12, wordBreak: "break-all" }}>
                    SHA-256: {selected.provenance_and_integrity.evidence_manifest_hash || "n/a"}
                  </div>
                  <div>Evidence IDs: <span className="mono">{selected.supporting_evidence_ids.join(", ") || "none"}</span></div>
                </div>
              </div>

              <div className="card-inset">
                <div className="kpi-label">Recommended Intervention</div>
                {selected.recommended_intervention ? (
                  <div style={{ marginTop: 6 }}>
                    <div className="mono"><strong>{selected.recommended_intervention.intervention_id}</strong></div>
                    <div>Target Component: <span className="mono">{selected.recommended_intervention.target_component}</span></div>
                    <div>Affected Services: <span className="mono">{selected.recommended_intervention.affected_operational_services.join(", ")}</span></div>
                    <div>Parameters: <span className="mono">{JSON.stringify(selected.recommended_intervention.parameters)}</span></div>
                    <div>Resource Cost: <span className="mono">{selected.recommended_intervention.resource_cost}</span></div>
                  </div>
                ) : (
                  <div style={{ marginTop: 6 }}>No actionable intervention recommended.</div>
                )}
              </div>
            </div>
          </div>

          <div className="grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))", gap: 16 }}>
            <div className="card">
              <div className="kpi-label">Source 1 — {selected.measured_telemetry.source_label}</div>
              <div style={{ marginTop: 6 }}>
                <div>Samples Captured: <strong>{selected.measured_telemetry.sample_count}</strong></div>
                <div>Anomalies: {selected.measured_telemetry.observed_anomalies.join(", ") || "None flagged"}</div>
                <div>Read-Only Observations: <strong>{selected.measured_telemetry.read_only_observations.length}</strong></div>
              </div>
            </div>

            <div className="card">
              <div className="kpi-label">Source 2 — Counterfactual Simulation Estimates ({selected.expected_impact.simulation_version})</div>
              <div style={{ marginTop: 6 }}>
                <div>Rehearsal Decision: <strong className="mono">{selected.expected_impact.rehearsal_decision}</strong></div>
                <div>Safety Verdict: <span className="mono">{selected.expected_impact.safety_verdict || "N/A"}</span></div>
                <div>Significant Metric Changes: <strong>{selected.expected_impact.key_metric_changes.length}</strong></div>
                <div className="kpi-sub" style={{ marginTop: 4 }}>{selected.expected_impact.simulation_disclaimer}</div>
              </div>
            </div>

            <div className="card">
              <div className="kpi-label">Source 3 — LLM Narrative (Non-Authoritative)</div>
              <div style={{ marginTop: 6 }}>
                <div>Model: <span className="mono">{selected.llm_narrative.generated_by_model || "none"}</span></div>
                <div style={{ marginTop: 4 }}>{selected.llm_narrative.incident_narrative || "No LLM narrative attached."}</div>
                <div className="kpi-sub" style={{ marginTop: 4 }}>{selected.llm_narrative.note}</div>
              </div>
            </div>
          </div>

          <div className="grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))", gap: 16 }}>
            <div className="card">
              <h4 className="card-title">Risks, Side Effects & Blast Radius</h4>
              <div className="kpi-label" style={{ marginTop: 8 }}>Risks</div>
              <ul>{selected.risks.map((x, i) => <li key={i}>{x}</li>)}</ul>
              <div className="kpi-label">Side Effects</div>
              <ul>{(selected.side_effects.length ? selected.side_effects : ["None listed"]).map((x, i) => <li key={i}>{x}</li>)}</ul>
              <div className="kpi-label">Blast Radius</div>
              <ul>{(selected.blast_radius.length ? selected.blast_radius : ["N/A"]).map((x, i) => <li key={i}>{x}</li>)}</ul>
              <div className="kpi-label">Preconditions</div>
              <ul>{selected.preconditions.map((x, i) => <li key={i}>{x}</li>)}</ul>
            </div>

            <div className="card">
              <h4 className="card-title">Validation, Acceptance & Monitoring</h4>
              <div className="kpi-label" style={{ marginTop: 8 }}>Validation Procedure</div>
              <ul>{(selected.validation_procedure.length ? selected.validation_procedure : ["Blocked / N/A"]).map((x, i) => <li key={i}>{x}</li>)}</ul>
              <div className="kpi-label">Acceptance Criteria</div>
              <ul>{(selected.acceptance_criteria.length ? selected.acceptance_criteria : ["Blocked / N/A"]).map((x, i) => <li key={i}>{x}</li>)}</ul>
              <div className="kpi-label">Monitoring Requirements</div>
              <ul>{selected.monitoring_requirements.map((x, i) => <li key={i}>{x}</li>)}</ul>
            </div>

            <div className="card">
              <h4 className="card-title">Rollback Triggers & Procedure</h4>
              <div className="kpi-label" style={{ marginTop: 8 }}>Rollback Triggers</div>
              <ul>{(selected.rollback_triggers.length ? selected.rollback_triggers : ["Blocked / N/A"]).map((x, i) => <li key={i}>{x}</li>)}</ul>
              <div className="kpi-label">Rollback Procedure</div>
              <ul>{(selected.rollback_procedure.length ? selected.rollback_procedure : ["Blocked / N/A"]).map((x, i) => <li key={i}>{x}</li>)}</ul>
            </div>
          </div>

          <div className="card">
            <div className="card-header">
              <div>
                <div className="section-eyebrow">Cryptographic Trust Chain</div>
                <h3 className="card-title" style={{ display: "flex", alignItems: "center", gap: 8 }}>
                  <ShieldCheck size={16} /> Evidence-to-Action Assurance Passport (canon-v1.0 SHA-256)
                </h3>
              </div>
              <button className="btn btn-primary" disabled={busy} onClick={handleVerifyPassport}>
                Verify Passport Hash
              </button>
            </div>
            <div className="trust-chain" aria-label="Evidence-to-Action Trust Chain">
              {[
                { label: "1. Evidence Manifest", active: Boolean(selected.provenance_and_integrity.evidence_manifest_hash) },
                { label: "2. Tournament", active: Boolean(selected.tournament_summary?.status) },
                { label: "3. Rollback Plan", active: Boolean(selected.rollback_readiness?.status) },
                { label: "4. Passport SHA-256", active: Boolean(selected.passport_hash) },
                { label: "5. Human Gate · NOT_EXECUTED", active: true },
              ].map((step) => (
                <div
                  key={step.label}
                  className={step.active ? "badge badge-info" : "badge badge-neutral"}
                  style={{ width: "100%", padding: "8px 10px", borderRadius: 8, textAlign: "center" }}
                >
                  {step.label}
                </div>
              ))}
            </div>
            <div className="hash-box">
              <div><strong>CURRENT PASSPORT HASH:</strong> {selected.passport_hash || "legacy-package (none)"}</div>
              <div><strong>APPROVAL BOUND HASH :</strong> {selected.bound_passport_hash || "not yet bound"}</div>
              <div><strong>TOURNAMENT STATUS   :</strong> {selected.tournament_summary?.status || "N/A"} ({selected.tournament_summary?.selected_candidate_key || "none"})</div>
              <div><strong>ROLLBACK READINESS  :</strong> {selected.rollback_readiness?.status || "PLAN_ONLY"}</div>
            </div>
            {selected.approval_invalidated && (
              <div className="alert alert-err" style={{ marginTop: 10, marginBottom: 0 }}>
                <strong>Approval Invalidated:</strong> This package was modified after a previous review. A fresh human decision is required against the new hash.
              </div>
            )}
            {passportCheck && (
              <div className={`alert ${passportCheck.valid_integrity && passportCheck.approval_binding_valid ? "alert-ok" : "alert-err"}`} style={{ marginTop: 10, marginBottom: 0 }}>
                <strong>Verification:</strong> integrity={String(passportCheck.valid_integrity)}, approval_binding={String(passportCheck.approval_binding_valid)}, requires_fresh_review={String(passportCheck.requires_fresh_review)}
                {passportCheck.findings.length > 0 && ` — ${passportCheck.findings.join("; ")}`}
              </div>
            )}
          </div>

          <div className="card">
            <div className="card-header">
              <h3 className="card-title">Human Approval Decision Gate</h3>
              <span className="badge badge-neutral">Permanent Status: NOT_EXECUTED</span>
            </div>

            {selected.human_approver && (
              <div className="alert alert-ok" style={{ marginBottom: 12 }}>
                <strong>Recorded Decision:</strong> {selected.human_approver.decision} by{" "}
                <span className="mono">{selected.human_approver.approver_id}</span> ({selected.human_approver.approver_role}) at{" "}
                <span className="mono">{selected.human_approver.decided_at}</span>
                {selected.human_approver.rationale ? ` — "${selected.human_approver.rationale}"` : ""}
              </div>
            )}

            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 2fr", gap: 12, marginBottom: 14 }}>
              <div className="field-group">
                <span className="field-label" style={{ color: "var(--text-subtle)" }}>Approver ID</span>
                <input
                  className="input"
                  placeholder="Approver ID"
                  value={approverId}
                  onChange={(e) => setApproverId(e.target.value)}
                />
              </div>
              <div className="field-group">
                <span className="field-label" style={{ color: "var(--text-subtle)" }}>Approver Role</span>
                <input
                  className="input"
                  placeholder="Approver Role"
                  value={approverRole}
                  onChange={(e) => setApproverRole(e.target.value)}
                />
              </div>
              <div className="field-group">
                <span className="field-label" style={{ color: "var(--text-subtle)" }}>Decision Rationale</span>
                <input
                  className="input"
                  placeholder="Recorded in immutable audit log"
                  value={rationale}
                  onChange={(e) => setRationale(e.target.value)}
                />
              </div>
            </div>

            <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
              <button
                className="btn btn-primary"
                disabled={busy || !canApprove}
                onClick={() => handleDecision("APPROVE")}
              >
                Approve Recommendation (No Execution)
              </button>
              <button
                className="btn"
                disabled={busy || !canReview}
                onClick={() => handleDecision("REQUEST_MODIFICATIONS")}
              >
                Request Modifications
              </button>
              <button
                className="btn btn-danger"
                disabled={busy || !canReview}
                onClick={() => handleDecision("REJECT")}
              >
                Reject Recommendation
              </button>
            </div>
          </div>

          <div className="card">
            <h3 className="card-title" style={{ marginBottom: 10 }}>Immutable Approval Audit Log</h3>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Timestamp</th>
                    <th>Event</th>
                    <th>Actor</th>
                    <th>Transition</th>
                    <th>Execution</th>
                    <th>Rationale</th>
                  </tr>
                </thead>
                <tbody>
                  {audit.map((a) => (
                    <tr key={a.audit_id}>
                      <td className="mono">{a.timestamp}</td>
                      <td className="mono">{a.event_type}</td>
                      <td className="mono">{a.actor}</td>
                      <td className="mono">
                        {a.previous_status || "NEW"} → {a.new_status}
                      </td>
                      <td>
                        <span className="badge badge-neutral">{a.execution_status}</span>
                      </td>
                      <td>{a.rationale || "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  );
};
