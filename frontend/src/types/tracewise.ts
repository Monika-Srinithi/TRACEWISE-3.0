export interface ServiceHealthItem {
  status: string;
  http_status?: number;
  probe_latency_ms?: number;
  checked_at?: string;
}

export interface TelemetrySnapshot {
  observation_timestamp: string;
  last_scrape_at: string;
  deployment_version: string;
  schema_version: string;
  services_health: Record<string, ServiceHealthItem>;
  services_metrics: {
    producer?: Record<string, any>;
    broker?: Record<string, any>;
    consumer?: Record<string, any>;
    schema_validator?: Record<string, any>;
    processor?: Record<string, any>;
  };
}

export interface TelemetrySample {
  observation_timestamp: string;
  producer_throughput_rps: number | null;
  producer_generated_count: number | null;
  broker_pending_count: number | null;
  broker_dead_letter_count: number | null;
  broker_queue_backlog: number | null;
  consumer_throughput_rps: number | null;
  consumer_latency_p50_ms: number | null;
  consumer_latency_p95_ms: number | null;
  consumer_latency_p99_ms: number | null;
  consumer_error_rate: number | null;
  validator_error_rate: number | null;
  validator_invalid_count: number | null;
  validator_valid_count: number | null;
  processor_throughput_rps: number | null;
  processor_latency_p50_ms: number | null;
  processor_latency_p95_ms: number | null;
  processor_latency_p99_ms: number | null;
  processor_error_rate: number | null;
  unhealthy_service_count: number;
}

export interface DiagnosisResponse {
  diagnosis_version: string;
  model_version: string;
  prior_scheme: string;
  status: string;
  observation_coverage: number;
  leading_hypothesis: string | null;
  leading_posterior: number;
  posteriors: Array<{
    hypothesis_id: string;
    prior_probability: number;
    log_likelihood: number;
    posterior_probability: number;
    rank: number;
  }>;
  evidence_report?: {
    summary?: string;
    supporting_features?: Array<Record<string, any>>;
    contradicting_features?: Array<Record<string, any>>;
    missing_features?: string[];
  };
  feature_vector?: {
    values: Record<string, number | null>;
    coverage: number;
    sample_count: number;
  };
}

export interface VerifiedDiagnosisResponse {
  decision_status: string;
  accepted_hypothesis: string | null;
  leading_bayesian_hypothesis: string | null;
  leading_bayesian_posterior: number;
  significance_level: number;
  prediction_set: string[];
  prediction_set_size: number;
  prediction_set_type: "EMPTY" | "SINGLETON" | "MULTIPLE";
  observation_coverage: number;
  evidence_quality: string;
  explanation: string;
  model_version: string;
  calibration_version: string;
  nonconformity_method: string;
  conformal_scores: Array<{
    hypothesis_id: string;
    nonconformity_score: number;
    conformal_p_value: number;
    included_in_set: boolean;
  }>;
}

export interface InvestigationResult {
  planner_version: string;
  selection_policy: string;
  initial_status: string;
  final_status: string;
  accepted_hypothesis?: string | null;
  conformal_guarantee_preserved: boolean;
  queries_executed: number;
  total_cost: number;
  total_latency_ms: number;
  initial_entropy: number;
  final_entropy: number;
  stop_reason: string;
  steps: Array<{
    step_index: number;
    query_id: string;
    expected_ig: number;
    actual_entropy_reduction: number;
    observation: {
      query_id: string;
      target_service: string;
      metric_name: string;
      value: number | null;
      observation_timestamp: string;
      error?: string | null;
    };
  }>;
  final_verified_response?: VerifiedDiagnosisResponse;
}

export interface VerificationReport {
  investigation_id: string;
  verifier_version: string;
  gate_decision: string;
  decision_rationale: string;
  accepted_hypothesis?: string | null;
  diagnosis_status: string;
  conformal_guarantee_preserved: boolean;
  id_validation: { valid: boolean; valid_ids: string[]; invalid_items: any[] };
  provenance_validation: { all_valid?: boolean; valid?: boolean; items: any[] };
  integrity_validation: { valid: boolean; findings: any[] };
  necessity_analysis: {
    leading_hypothesis: string | null;
    items: Array<{
      evidence_id: string;
      target_feature_name: string;
      necessity_class: string;
      top_prob_delta: number;
      total_variation_distance: number;
    }>;
  };
  manifest?: {
    investigation_id: string;
    manifest_hash: string;
    record_count?: number;
    created_at?: string;
  };
  verified_at?: string;
}

export interface RehearsalReport {
  experiment_id: string;
  investigation_id: string;
  diagnosis_reference: string | null;
  evidence_manifest_hash: string | null;
  verified_evidence_ids: string[];
  manifest_verified: boolean;
  simulation_version: string;
  seed: number;
  timestamp: string;
  intervention_id: string;
  decision: string;
  decision_rationale: string;
  simulation_disclaimer: string;
  counterfactual_result?: {
    baseline_outcome: { mean_metrics: Record<string, number>; n_repetitions: number };
    intervention_outcome: { mean_metrics: Record<string, number>; n_repetitions: number };
    metric_comparisons: Array<{
      metric: string;
      direction: string;
      baseline_mean: number;
      intervention_mean: number;
      absolute_change: number;
      relative_change_pct: number;
      ci95_low: number;
      ci95_high: number;
      cohens_d: number;
      improved: boolean;
      regressed: boolean;
    }>;
    safety_assessment: {
      verdict: string;
      hard_violations: string[];
      warnings: string[];
      rationale: string;
    };
  };
}

export interface TimelinePhaseItem {
  phase: string;
  status: "pending" | "running" | "completed" | "rejected" | "failed";
  detail: string;
  timestamp?: string;
  referenceId?: string;
}

export interface AgentToolCall {
  tool_name: string;
  endpoint: string;
  method: string;
  request_summary: Record<string, any>;
  response_summary: Record<string, any>;
  status_code?: number | null;
  duration_ms: number;
  timestamp: string;
  error?: string | null;
}

export interface AgentExecutionState {
  agent_id: string;
  agent_name: string;
  role: string;
  dependencies: string[];
  status: "waiting" | "running" | "completed" | "failed" | "rejected" | "paused" | "cancelled";
  current_task: string;
  model_used?: string | null;
  llm_request_prompt?: string | null;
  llm_response_text?: string | null;
  tool_calls: AgentToolCall[];
  structured_output: Record<string, any>;
  started_at?: string | null;
  completed_at?: string | null;
  duration_ms?: number | null;
  error?: string | null;
}

export interface AgentMessageItem {
  message_id: string;
  workflow_id: string;
  experiment_id: string;
  sender: string;
  receiver: string;
  content: string;
  evidence_refs: string[];
  timestamp: string;
}

export interface WorkflowEventItem {
  event_id: string;
  workflow_id: string;
  experiment_id: string;
  event_type: string;
  agent_id?: string | null;
  message: string;
  payload: Record<string, any>;
  timestamp: string;
}

export interface FinalAgentDecision {
  verdict: "ACCEPT" | "ABSTAIN" | "REJECT" | "UNSAFE";
  leading_hypothesis?: string | null;
  accepted_hypothesis?: string | null;
  bayesian_posterior: number;
  conformal_decision: string;
  conformal_prediction_set: string[];
  evidence_gate_decision: string;
  counterfactual_decision: string;
  counterfactual_safety_verdict?: string | null;
  supporting_evidence: string[];
  contradictory_or_missing_evidence: string[];
  limitations: string[];
  summary: string;
  approval_package_id?: string | null;
  approval_status?: string | null;
  execution_status?: "NOT_EXECUTED";
}

export interface WorkflowRun {
  workflow_id: string;
  experiment_id: string;
  data_source: "LIVE_OPERATIONAL" | "EVALUATION_FIXTURE";
  status: "pending" | "running" | "paused" | "completed" | "failed" | "cancelled";
  model_name: string;
  created_at: string;
  updated_at: string;
  completed_at?: string | null;
  agents: Record<string, AgentExecutionState>;
  messages: AgentMessageItem[];
  events: WorkflowEventItem[];
  final_decision?: FinalAgentDecision | null;
  approval_package?: ApprovalPackage | null;
  error?: string | null;
}

export interface ApprovalPackage {
  package_id: string;
  experiment_id: string;
  workflow_id?: string | null;
  incident_summary: string;
  verified_root_cause?: string | null;
  diagnosis_status: string;
  bayesian_posterior: number;
  conformal_prediction_set: string[];
  supporting_evidence_ids: string[];
  provenance_and_integrity: {
    evidence_gate_decision: string;
    manifest_verified: boolean;
    evidence_manifest_hash?: string | null;
    id_all_valid?: boolean | null;
    provenance_all_verified?: boolean | null;
    integrity_valid?: boolean | null;
    conformal_guarantee_preserved?: boolean | null;
  };
  recommended_intervention?: {
    intervention_id: string;
    target_component: string;
    affected_operational_services: string[];
    description: string;
    parameters: Record<string, number>;
    expected_effects: Record<string, string>;
    resource_cost: number;
    catalogue_discrepancy_note?: string | null;
  } | null;
  technical_justification: string;
  expected_impact: {
    simulation_version: string;
    rehearsal_experiment_id?: string | null;
    rehearsal_decision: string;
    safety_verdict?: string | null;
    n_repetitions?: number | null;
    seed?: number | null;
    hard_violations: string[];
    warnings: string[];
    key_metric_changes: Array<{
      metric: string;
      direction: string;
      baseline_mean: number;
      intervention_mean: number;
      absolute_change: number;
      relative_change_pct: number;
      ci95_low: number;
      ci95_high: number;
      cohens_d: number;
      improved: boolean;
      regressed: boolean;
    }>;
    simulation_disclaimer: string;
  };
  risks: string[];
  side_effects: string[];
  blast_radius: string[];
  preconditions: string[];
  validation_procedure: string[];
  acceptance_criteria: string[];
  monitoring_requirements: string[];
  rollback_triggers: string[];
  rollback_procedure: string[];
  measured_telemetry: {
    source_label: "MEASURED_LIVE_TELEMETRY" | "EVALUATION_FIXTURE";
    sample_count: number;
    latest_sample: Record<string, any>;
    observed_anomalies: string[];
    read_only_observations: Array<Record<string, any>>;
  };
  llm_narrative: {
    generated_by_model?: string | null;
    authoritative: false;
    incident_narrative?: string | null;
    justification_narrative?: string | null;
    note: string;
  };
  human_approver?: {
    approver_id: string;
    approver_role?: string | null;
    decision: "APPROVE" | "REJECT" | "REQUEST_MODIFICATIONS";
    rationale?: string | null;
    decided_at: string;
  } | null;
  created_at: string;
  updated_at: string;
  approval_status:
    | "PENDING_HUMAN_APPROVAL"
    | "APPROVED_NOT_EXECUTED"
    | "REJECTED"
    | "MODIFICATIONS_REQUESTED"
    | "BLOCKED_INELIGIBLE"
    | "INCOMPLETE_PACKAGE";
  execution_status: "NOT_EXECUTED";
  eligibility_reasons: string[];
  tournament_summary?: TournamentResult | null;
  rollback_readiness?: RollbackReadinessReport | null;
  passport_hash?: string | null;
  bound_passport_hash?: string | null;
  approval_invalidated?: boolean;
  non_execution_notice: string;
}

export interface TournamentCandidateResult {
  candidate_key: string;
  intervention_id: string;
  target_component: string;
  parameters: Record<string, number>;
  resource_cost: number;
  expected_benefit: number;
  max_side_effect_risk: number;
  uncertainty_width: number;
  baseline_metrics: Record<string, number>;
  simulated_post_metrics: Record<string, number>;
  primary_metric_comparisons: Array<Record<string, any>>;
  rehearsal_decision: string;
  safety_verdict: string;
  hard_violations: string[];
  warnings: string[];
  eligible: boolean;
  pareto_optimal: boolean;
  vetoed_by_safety: boolean;
  rejection_reason?: string | null;
}

export interface TournamentResult {
  scenario_hypothesis: string;
  simulation_version: string;
  seed: number;
  n_repetitions: number;
  seeds: number[];
  status: "RECOMMENDATION_SELECTED" | "NO_RECOMMENDATION";
  selected_candidate_key?: string | null;
  selected_intervention_id?: string | null;
  selected_parameters: Record<string, number>;
  pareto_frontier_keys: string[];
  candidates: TournamentCandidateResult[];
  selection_method: string;
  rationale: string;
  simulation_disclaimer: string;
}

export interface RollbackReadinessReport {
  status: "ROLLBACK_VERIFIED_IN_SIMULATION" | "ROLLBACK_FAILED" | "ROLLBACK_UNVERIFIED" | "PLAN_ONLY";
  scenario_hypothesis?: string | null;
  intervention_id?: string | null;
  seed?: number | null;
  n_repetitions?: number | null;
  required_pre_intervention_state: string[];
  rollback_trigger_conditions: string[];
  required_recovery_information: string[];
  simulated_restoration_steps: string[];
  recovery_validation_checks: string[];
  residual_deviation_by_metric: Record<string, number>;
  failure_reasons: string[];
  remaining_uncertainty: string[];
  simulation_disclaimer: string;
}

export interface PassportVerificationResult {
  package_id: string;
  valid_integrity: boolean;
  approval_binding_valid: boolean;
  requires_fresh_review: boolean;
  stored_passport_hash?: string | null;
  recomputed_passport_hash: string;
  bound_passport_hash?: string | null;
  canonical_version: string;
  findings: string[];
}

export interface ApprovalAuditEntry {
  audit_id: string;
  package_id: string;
  event_type: string;
  actor: string;
  actor_role?: string | null;
  previous_status?: string | null;
  new_status: string;
  rationale?: string | null;
  execution_status: "NOT_EXECUTED";
  timestamp: string;
}
