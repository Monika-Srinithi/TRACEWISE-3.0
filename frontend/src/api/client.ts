import type {
  ApprovalAuditEntry,
  ApprovalPackage,
  DiagnosisResponse,
  InvestigationResult,
  PassportVerificationResult,
  RehearsalReport,
  RollbackReadinessReport,
  TelemetrySample,
  TelemetrySnapshot,
  TournamentResult,
  VerificationReport,
  VerifiedDiagnosisResponse,
} from "../types/tracewise";

async function fetchJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers || {}),
    },
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`HTTP ${res.status}: ${text}`);
  }
  return res.json() as Promise<T>;
}

export function snapshotToSample(
  snap: TelemetrySnapshot,
  brokerMetrics?: Record<string, any> | null
): TelemetrySample {
  const sm = snap.services_metrics || {};
  const sh = snap.services_health || {};
  const unhealthy = Object.values(sh).filter((s) => s.status !== "UP").length;
  const prod = sm.producer || {};
  const broker = brokerMetrics || sm.broker || {};
  const cons = sm.consumer || {};
  const val = sm.schema_validator || {};
  const proc = sm.processor || {};

  return {
    observation_timestamp: snap.observation_timestamp,
    producer_throughput_rps: prod.throughput_rps ?? null,
    producer_generated_count: prod.extra?.generated_count ?? prod.request_count ?? null,
    broker_pending_count: broker.pending_count ?? null,
    broker_dead_letter_count: broker.dead_letter_count ?? null,
    broker_queue_backlog: broker.queue_backlog ?? null,
    consumer_throughput_rps: cons.throughput_rps ?? null,
    consumer_latency_p50_ms: cons.latency_p50_ms ?? null,
    consumer_latency_p95_ms: cons.latency_p95_ms ?? null,
    consumer_latency_p99_ms: cons.latency_p99_ms ?? null,
    consumer_error_rate: cons.error_rate ?? null,
    validator_error_rate: val.error_rate ?? null,
    validator_invalid_count: val.extra?.invalid_count ?? null,
    validator_valid_count: val.extra?.valid_count ?? null,
    processor_throughput_rps: proc.throughput_rps ?? null,
    processor_latency_p50_ms: proc.latency_p50_ms ?? null,
    processor_latency_p95_ms: proc.latency_p95_ms ?? null,
    processor_latency_p99_ms: proc.latency_p99_ms ?? null,
    processor_error_rate: proc.error_rate ?? null,
    unhealthy_service_count: unhealthy,
  };
}

export function samplesToFeatureVector(samples: TelemetrySample[], coverage = 1.0) {
  const n = Math.max(samples.length, 1);
  const avg = (vals: Array<number | null>) => {
    const valid = vals.filter((v): v is number => v !== null && Number.isFinite(v));
    return valid.length ? valid.reduce((a, b) => a + b, 0) / valid.length : null;
  };
  const maxVal = (vals: Array<number | null>) => {
    const valid = vals.filter((v): v is number => v !== null && Number.isFinite(v));
    return valid.length ? Math.max(...valid) : null;
  };

  const pendVals = samples.map((s) => s.broker_pending_count);
  const pendValid = pendVals.filter((v): v is number => v !== null && Number.isFinite(v));
  const slope =
    pendValid.length >= 2
      ? (pendValid[pendValid.length - 1] - pendValid[0]) / Math.max(pendValid.length - 1, 1)
      : 0.0;

  const consLat = maxVal(samples.map((s) => s.consumer_latency_p99_ms));
  const procLat = maxVal(samples.map((s) => s.processor_latency_p99_ms));

  return {
    feature_version: "twin-feat-v1.0",
    window_start: samples[0]?.observation_timestamp || new Date().toISOString(),
    window_end: samples[n - 1]?.observation_timestamp || new Date().toISOString(),
    sample_count: samples.length,
    values: {
      producer_gen_rate: avg(samples.map((s) => s.producer_throughput_rps)),
      validator_invalid_rate: avg(samples.map((s) => s.validator_error_rate)),
      broker_dead_letter_rate: avg(samples.map((s) => s.broker_dead_letter_count)),
      broker_pending_count__mean: avg(pendVals),
      broker_pending_count__slope: slope,
      consumer_latency_p99_ms__max: consLat,
      validator_error_rate__mean: avg(samples.map((s) => s.validator_error_rate)),
      processor_latency_p99_ms__max: procLat,
      processor_to_consumer_latency_ratio:
        consLat && procLat && consLat > 0 ? procLat / consLat : null,
      unhealthy_service_count__mean: avg(samples.map((s) => s.unhealthy_service_count)),
    },
    coverage,
  };
}

export const api = {
  // Phase 1
  getTelemetrySnapshot: () =>
    fetchJson<TelemetrySnapshot>("/api/telemetry/snapshot?refresh=true"),
  getShipments: (limit = 25) =>
    fetchJson<any[]>(`/api/processor/shipments?limit=${limit}`),
  getBrokerMetrics: () =>
    fetchJson<Record<string, any>>("/api/broker/streams/shipment_events/metrics"),

  // Phase 2
  getFaultCatalogue: () =>
    fetchJson<any>("/api/faults/fault-catalogue"),
  getExperiments: (token: string) =>
    fetchJson<any[]>("/api/faults/experiments", {
      headers: { "X-Fault-Controller-Token": token },
    }),
  createExperiment: (token: string, body: any) =>
    fetchJson<any>("/api/faults/experiments", {
      method: "POST",
      headers: { "X-Fault-Controller-Token": token },
      body: JSON.stringify(body),
    }),
  startExperiment: (token: string, id: string) =>
    fetchJson<any>(`/api/faults/experiments/${id}/start`, {
      method: "POST",
      headers: { "X-Fault-Controller-Token": token },
    }),
  stopExperiment: (token: string, id: string) =>
    fetchJson<any>(`/api/faults/experiments/${id}/stop`, {
      method: "POST",
      headers: { "X-Fault-Controller-Token": token },
    }),

  // Phase 4 & 5
  diagnose: (samples: TelemetrySample[]) =>
    fetchJson<DiagnosisResponse>("/api/diagnosis/diagnose", {
      method: "POST",
      body: JSON.stringify({ samples }),
    }),
  diagnoseVerified: (samples: TelemetrySample[]) =>
    fetchJson<VerifiedDiagnosisResponse>("/api/abstention/diagnose/verified", {
      method: "POST",
      body: JSON.stringify({ samples }),
    }),

  // Phase 6
  getQueryCatalogue: () =>
    fetchJson<any[]>("/api/investigation/query-catalogue"),
  executeQuery: (queryId: string) =>
    fetchJson<any>("/api/investigation/execute", {
      method: "POST",
      body: JSON.stringify({ query_id: queryId }),
    }),
  runInvestigation: (samples: TelemetrySample[], policy = "cost_aware_ig", maxSteps = 4) =>
    fetchJson<InvestigationResult>("/api/investigation/run", {
      method: "POST",
      body: JSON.stringify({
        initial_feature_vector: samplesToFeatureVector(samples),
        selection_policy: policy,
        max_steps: maxSteps,
      }),
    }),

  // Phase 7
  commitEvidence: (investigationId: string, evidenceRecords: any[]) =>
    fetchJson<any>("/api/evidence/commit", {
      method: "POST",
      body: JSON.stringify({ investigation_id: investigationId, evidence_records: evidenceRecords }),
    }),
  verifyEvidence: (body: any) =>
    fetchJson<VerificationReport>("/api/evidence/verify", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  // Phase 8
  getInterventions: () =>
    fetchJson<any[]>("/api/counterfactual/interventions"),
  planInterventions: (diagnosedHypothesis: string) =>
    fetchJson<any[]>("/api/counterfactual/plan", {
      method: "POST",
      body: JSON.stringify({ diagnosed_hypothesis: diagnosedHypothesis, include_negative_control: false }),
    }),
  rehearseIntervention: (body: any) =>
    fetchJson<RehearsalReport>("/api/counterfactual/rehearse", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  // Agentic Orchestration (Port 8019)
  getAgentsHealth: () => fetchJson<any>("/api/agents/health"),
  startAgentWorkflow: (body: any) =>
    fetchJson<any>("/api/agents/workflows/start", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  listAgentWorkflows: (limit = 20) =>
    fetchJson<any[]>(`/api/agents/workflows?limit=${limit}`),
  getAgentWorkflow: (workflowId: string) =>
    fetchJson<any>(`/api/agents/workflows/${workflowId}`),
  pauseAgentWorkflow: (workflowId: string) =>
    fetchJson<any>(`/api/agents/workflows/${workflowId}/pause`, { method: "POST" }),
  resumeAgentWorkflow: (workflowId: string) =>
    fetchJson<any>(`/api/agents/workflows/${workflowId}/resume`, { method: "POST" }),
  cancelAgentWorkflow: (workflowId: string) =>
    fetchJson<any>(`/api/agents/workflows/${workflowId}/cancel`, { method: "POST" }),

  // Phase 9 Remediation & Human Approval Gate (Port 8020)
  getRemediationHealth: () => fetchJson<any>("/api/remediation/health"),
  getCatalogueMapping: () => fetchJson<any>("/api/remediation/catalogue-mapping"),
  listApprovalPackages: (limit = 50) =>
    fetchJson<ApprovalPackage[]>(`/api/remediation/packages?limit=${limit}`),
  getApprovalPackage: (packageId: string) =>
    fetchJson<ApprovalPackage>(`/api/remediation/packages/${packageId}`),
  getApprovalAudit: (packageId: string) =>
    fetchJson<ApprovalAuditEntry[]>(`/api/remediation/packages/${packageId}/audit`),
  generateApprovalPackage: (body: any) =>
    fetchJson<ApprovalPackage>("/api/remediation/packages/generate", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  submitApprovalDecision: (
    packageId: string,
    body: {
      approver_id: string;
      approver_role?: string;
      decision: "APPROVE" | "REJECT" | "REQUEST_MODIFICATIONS";
      rationale?: string;
      expected_passport_hash?: string;
    }
  ) =>
    fetchJson<ApprovalPackage>(`/api/remediation/packages/${packageId}/decision`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  verifyPassport: (packageId: string) =>
    fetchJson<PassportVerificationResult>(`/api/remediation/packages/${packageId}/verify-passport`),
  runTournament: (body: {
    scenario_hypothesis: string;
    diagnosis_status?: string;
    evidence_gate_decision?: string;
    manifest_verified?: boolean;
    seed?: number;
    n_repetitions?: number;
  }) =>
    fetchJson<TournamentResult>("/api/remediation/tournament/run", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  simulateRollback: (body: {
    scenario_hypothesis: string;
    intervention_id: string;
    parameters?: Record<string, number>;
    seed?: number;
    n_repetitions?: number;
    residual_spike_ms?: number;
  }) =>
    fetchJson<RollbackReadinessReport>("/api/remediation/rollback/simulate", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  planInvestigationQueries: (samples: TelemetrySample[]) =>
    fetchJson<any[]>("/api/investigation/plan", {
      method: "POST",
      body: JSON.stringify({
        feature_vector: samplesToFeatureVector(samples),
        selection_policy: "cost_aware_ig",
      }),
    }),
};
