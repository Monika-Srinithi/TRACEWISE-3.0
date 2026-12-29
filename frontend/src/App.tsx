import React, { useCallback, useEffect, useState } from "react";
import {
  Activity,
  Bot,
  Brain,
  CheckCircle2,
  ClipboardCheck,
  GitBranch,
  LayoutDashboard,
  Menu,
  Network,
  RefreshCw,
  Scale,
  Search,
  ShieldCheck,
  Swords,
} from "lucide-react";
import { api, samplesToFeatureVector, snapshotToSample } from "./api/client";
import { AgenticWorkflowView } from "./components/AgenticWorkflowView";
import { ApprovalPackageView } from "./components/ApprovalPackageView";
import { ArenaView } from "./components/ArenaView";
import { BlastRadiusView } from "./components/BlastRadiusView";
import { CounterfactualView } from "./components/CounterfactualView";
import { DiagnosisView } from "./components/DiagnosisView";
import { EvidenceView } from "./components/EvidenceView";
import { HypothesisDuelView } from "./components/HypothesisDuelView";
import { InvestigationView } from "./components/InvestigationView";
import { LiveOperationsView } from "./components/LiveOperationsView";
import { OverviewView } from "./components/OverviewView";
import { TimelineView } from "./components/TimelineView";
import type {
  DiagnosisResponse,
  InvestigationResult,
  RehearsalReport,
  TelemetrySample,
  TelemetrySnapshot,
  TimelinePhaseItem,
  VerificationReport,
  VerifiedDiagnosisResponse,
} from "./types/tracewise";

type TabId =
  | "agentic"
  | "overview"
  | "live"
  | "diagnosis"
  | "investigation"
  | "evidence"
  | "counterfactual"
  | "arena"
  | "duel"
  | "blast"
  | "approval"
  | "timeline";

const KNOWN_FIXTURE_SAMPLES: TelemetrySample[] = [
  {
    observation_timestamp: "2026-12-21T10:35:00.000Z",
    producer_throughput_rps: 3.1,
    producer_generated_count: 15,
    broker_pending_count: 1.0,
    broker_dead_letter_count: 12.0,
    broker_queue_backlog: 1.0,
    consumer_throughput_rps: 1.2,
    consumer_latency_p50_ms: 420.0,
    consumer_latency_p95_ms: 1900.0,
    consumer_latency_p99_ms: 7200.0,
    consumer_error_rate: 0.05,
    validator_error_rate: 0.82,
    validator_invalid_count: 12,
    validator_valid_count: 3,
    processor_throughput_rps: 1.1,
    processor_latency_p50_ms: 25.0,
    processor_latency_p95_ms: 55.0,
    processor_latency_p99_ms: 85.0,
    processor_error_rate: 0.0,
    unhealthy_service_count: 0,
  },
  {
    observation_timestamp: "2026-12-21T10:35:00.300Z",
    producer_throughput_rps: 3.2,
    producer_generated_count: 16,
    broker_pending_count: 1.5,
    broker_dead_letter_count: 14.0,
    broker_queue_backlog: 1.5,
    consumer_throughput_rps: 1.1,
    consumer_latency_p50_ms: 440.0,
    consumer_latency_p95_ms: 2100.0,
    consumer_latency_p99_ms: 7350.0,
    consumer_error_rate: 0.06,
    validator_error_rate: 0.85,
    validator_invalid_count: 13,
    validator_valid_count: 3,
    processor_throughput_rps: 1.0,
    processor_latency_p50_ms: 26.0,
    processor_latency_p95_ms: 58.0,
    processor_latency_p99_ms: 90.0,
    processor_error_rate: 0.0,
    unhealthy_service_count: 0,
  },
  {
    observation_timestamp: "2026-12-21T10:35:00.600Z",
    producer_throughput_rps: 3.0,
    producer_generated_count: 17,
    broker_pending_count: 2.0,
    broker_dead_letter_count: 15.0,
    broker_queue_backlog: 2.0,
    consumer_throughput_rps: 1.15,
    consumer_latency_p50_ms: 450.0,
    consumer_latency_p95_ms: 2200.0,
    consumer_latency_p99_ms: 7400.0,
    consumer_error_rate: 0.05,
    validator_error_rate: 0.84,
    validator_invalid_count: 14,
    validator_valid_count: 3,
    processor_throughput_rps: 1.1,
    processor_latency_p50_ms: 24.0,
    processor_latency_p95_ms: 56.0,
    processor_latency_p99_ms: 88.0,
    processor_error_rate: 0.0,
    unhealthy_service_count: 0,
  },
];

const UNKNOWN_FIXTURE_SAMPLES: TelemetrySample[] = [
  {
    observation_timestamp: "2026-12-21T15:01:00.000Z",
    producer_throughput_rps: 3.3,
    producer_generated_count: 20,
    broker_pending_count: 4.0,
    broker_dead_letter_count: 0.0,
    broker_queue_backlog: 4.0,
    consumer_throughput_rps: 2.5,
    consumer_latency_p50_ms: 150.0,
    consumer_latency_p95_ms: 420.0,
    consumer_latency_p99_ms: 700.0,
    consumer_error_rate: 0.0,
    validator_error_rate: 0.92,
    validator_invalid_count: 18,
    validator_valid_count: 2,
    processor_throughput_rps: 0.2,
    processor_latency_p50_ms: 4100.0,
    processor_latency_p95_ms: 7800.0,
    processor_latency_p99_ms: 9200.0,
    processor_error_rate: 0.45,
    unhealthy_service_count: 3,
  },
  {
    observation_timestamp: "2026-12-21T15:01:00.300Z",
    producer_throughput_rps: 3.1,
    producer_generated_count: 21,
    broker_pending_count: 6.0,
    broker_dead_letter_count: 0.0,
    broker_queue_backlog: 6.0,
    consumer_throughput_rps: 2.2,
    consumer_latency_p50_ms: 170.0,
    consumer_latency_p95_ms: 450.0,
    consumer_latency_p99_ms: 760.0,
    consumer_error_rate: 0.0,
    validator_error_rate: 0.95,
    validator_invalid_count: 19,
    validator_valid_count: 1,
    processor_throughput_rps: 0.15,
    processor_latency_p50_ms: 4300.0,
    processor_latency_p95_ms: 8100.0,
    processor_latency_p99_ms: 9500.0,
    processor_error_rate: 0.5,
    unhealthy_service_count: 3,
  },
  {
    observation_timestamp: "2026-12-21T15:01:00.600Z",
    producer_throughput_rps: 3.2,
    producer_generated_count: 22,
    broker_pending_count: 8.0,
    broker_dead_letter_count: 0.0,
    broker_queue_backlog: 8.0,
    consumer_throughput_rps: 2.1,
    consumer_latency_p50_ms: 190.0,
    consumer_latency_p95_ms: 480.0,
    consumer_latency_p99_ms: 810.0,
    consumer_error_rate: 0.0,
    validator_error_rate: 0.94,
    validator_invalid_count: 20,
    validator_valid_count: 1,
    processor_throughput_rps: 0.18,
    processor_latency_p50_ms: 4400.0,
    processor_latency_p95_ms: 8400.0,
    processor_latency_p99_ms: 9800.0,
    processor_error_rate: 0.52,
    unhealthy_service_count: 3,
  },
];

export default function App() {
  const [tab, setTab] = useState<TabId>("agentic");
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [polling, setPolling] = useState(true);
  const [snapshot, setSnapshot] = useState<TelemetrySnapshot | null>(null);
  const [history, setHistory] = useState<TelemetrySample[]>([]);
  const [shipments, setShipments] = useState<any[]>([]);
  const [faultCatalogue, setFaultCatalogue] = useState<any>(null);
  const [experiments, setExperiments] = useState<any[]>([]);
  const [controllerToken, setControllerToken] = useState<string>(
    () => (import.meta as any).env?.VITE_FAULT_CONTROLLER_TOKEN || ""
  );
  const [serviceHealthExtra, setServiceHealthExtra] = useState<Record<string, string>>({});
  const [pollError, setPollError] = useState<string | null>(null);

  const [capturedSamples, setCapturedSamples] = useState<TelemetrySample[]>([]);
  const [sampleSourceLabel, setSampleSourceLabel] = useState("No samples captured yet");
  const [diagnosis, setDiagnosis] = useState<DiagnosisResponse | null>(null);
  const [verified, setVerified] = useState<VerifiedDiagnosisResponse | null>(null);
  const [diagBusy, setDiagBusy] = useState(false);
  const [diagError, setDiagError] = useState<string | null>(null);

  const [queryCatalogue, setQueryCatalogue] = useState<any[]>([]);
  const [investigation, setInvestigation] = useState<InvestigationResult | null>(null);
  const [invBusy, setInvBusy] = useState(false);

  const [verification, setVerification] = useState<VerificationReport | null>(null);
  const [tamperedCheck, setTamperedCheck] = useState<{ valid: boolean; findings: any[] } | null>(null);
  const [evBusy, setEvBusy] = useState(false);
  const [evError, setEvError] = useState<string | null>(null);

  const [interventions, setInterventions] = useState<any[]>([]);
  const [rehearsal, setRehearsal] = useState<RehearsalReport | null>(null);
  const [cfBusy, setCfBusy] = useState(false);
  const [cfError, setCfError] = useState<string | null>(null);

  const [activeExperimentId, setActiveExperimentId] = useState<string>(() => `RUN_LIVE_${Date.now().toString(36).toUpperCase()}`);
  const [pipelineBusy, setPipelineBusy] = useState(false);

  const [timeline, setTimeline] = useState<TimelinePhaseItem[]>([
    { phase: "Phase 1: Live Operational Data", status: "pending", detail: "Polling live platform snapshot" },
    { phase: "Phase 2: Fault Injection and Ground Truth", status: "pending", detail: "No active fault experiment" },
    { phase: "Phase 3: Learned Twin Fingerprint", status: "pending", detail: "Frozen twin-fp-v2-calibrated ready" },
    { phase: "Phase 4: Bayesian Differential Diagnosis", status: "pending", detail: "Awaiting telemetry sample batch" },
    { phase: "Phase 5: Conformal-Style Abstention", status: "pending", detail: "Awaiting conformal gate check" },
    { phase: "Phase 6: Information-Gain Investigation", status: "pending", detail: "Awaiting adaptive investigation" },
    { phase: "Phase 7: Evidence-ID Verification", status: "pending", detail: "Awaiting SHA-256 manifest & necessity check" },
    { phase: "Phase 8: Counterfactual Fix Rehearsal", status: "pending", detail: "Awaiting isolated twin simulation" },
  ]);

  const updateTimeline = useCallback(
    (phase: string, status: TimelinePhaseItem["status"], detail: string, referenceId?: string) => {
      setTimeline((prev) =>
        prev.map((item) =>
          item.phase === phase
            ? { ...item, status, detail, referenceId, timestamp: new Date().toISOString() }
            : item
        )
      );
    },
    []
  );

  const refreshFaults = useCallback(async () => {
    try {
      const exps = await api.getExperiments(controllerToken);
      setExperiments(exps);
      const running = exps.find((e) => e.status === "RUNNING");
      if (running) {
        setActiveExperimentId(running.experiment_id);
        updateTimeline(
          "Phase 2: Fault Injection and Ground Truth",
          "running",
          `Active fault: ${(running.faults || []).map((f: any) => f.fault_type).join("+")}`,
          running.experiment_id
        );
      }
    } catch {
      // Token may be invalid or fault controller offline
    }
  }, [controllerToken, updateTimeline]);

  const refreshLive = useCallback(async () => {
    try {
      const [snap, ships, bm] = await Promise.all([
        api.getTelemetrySnapshot(),
        api.getShipments(20).catch(() => []),
        api.getBrokerMetrics().catch(() => null),
      ]);
      if (bm && snap.services_metrics) {
        snap.services_metrics.broker = bm;
      }
      setSnapshot(snap);
      setShipments(ships);
      const sample = snapshotToSample(snap, bm);
      setHistory((prev) => [...prev.slice(-29), sample]);
      setPollError(null);
      updateTimeline(
        "Phase 1: Live Operational Data",
        "completed",
        `Scraped ${Object.keys(snap.services_health).length} services (backlog=${sample.broker_pending_count ?? "MISSING"})`
      );
    } catch (err: any) {
      setPollError(err.message);
      updateTimeline("Phase 1: Live Operational Data", "failed", err.message);
    }
  }, [updateTimeline]);

  useEffect(() => {
    refreshLive();
    refreshFaults();
    api.getFaultCatalogue().then(setFaultCatalogue).catch(() => {});
    api.getQueryCatalogue().then(setQueryCatalogue).catch(() => {});
    api.getInterventions().then(setInterventions).catch(() => {});

    Promise.allSettled([
      fetch("/api/faults/health").then((r) => r.json()),
      fetch("/api/diagnosis/health").then((r) => r.json()),
      fetch("/api/abstention/health").then((r) => r.json()),
      fetch("/api/investigation/health").then((r) => r.json()),
      fetch("/api/evidence/health").then((r) => r.json()),
      fetch("/api/counterfactual/health").then((r) => r.json()),
    ]).then((results) => {
      const names = [
        "fault_controller (8007)",
        "diagnosis_p4 (8014)",
        "abstention_p5 (8015)",
        "investigation_p6 (8016)",
        "evidence_p7 (8017)",
        "counterfactual_p8 (8018)",
      ];
      const map: Record<string, string> = {};
      results.forEach((r, i) => {
        map[names[i]] = r.status === "fulfilled" ? r.value.status || "healthy" : "DOWN";
      });
      setServiceHealthExtra(map);
    });
  }, [refreshLive, refreshFaults]);

  useEffect(() => {
    if (!polling) return;
    const id = setInterval(() => {
      refreshLive();
      refreshFaults();
    }, 3000);
    return () => clearInterval(id);
  }, [polling, refreshLive, refreshFaults]);

  const runDiagnosisOnSamples = async (samples: TelemetrySample[], label: string) => {
    setDiagBusy(true);
    setDiagError(null);
    setCapturedSamples(samples);
    setSampleSourceLabel(label);
    try {
      const [d, v] = await Promise.all([api.diagnose(samples), api.diagnoseVerified(samples)]);
      setDiagnosis(d);
      setVerified(v);
      updateTimeline(
        "Phase 3: Learned Twin Fingerprint",
        "completed",
        `${d.model_version} · coverage ${(d.observation_coverage * 100).toFixed(0)}%`
      );
      updateTimeline(
        "Phase 4: Bayesian Differential Diagnosis",
        "completed",
        `Leading: ${d.leading_hypothesis} (${(d.leading_posterior * 100).toFixed(1)}%)`
      );
      updateTimeline(
        "Phase 5: Conformal-Style Abstention",
        v.decision_status === "ACCEPTED_KNOWN_DIAGNOSIS" ? "completed" : "rejected",
        `${v.decision_status} · Set size=${v.prediction_set_size}`
      );
    } catch (err: any) {
      setDiagError(err.message);
      updateTimeline("Phase 4: Bayesian Differential Diagnosis", "failed", err.message);
    } finally {
      setDiagBusy(false);
    }
  };

  const handleCaptureAndDiagnoseLive = async () => {
    setDiagBusy(true);
    setDiagError(null);
    try {
      const batch: TelemetrySample[] = [];
      for (let i = 0; i < 3; i++) {
        const [snap, bm] = await Promise.all([
          api.getTelemetrySnapshot(),
          api.getBrokerMetrics().catch(() => null),
        ]);
        batch.push(snapshotToSample(snap, bm));
        if (i < 2) await new Promise((res) => setTimeout(res, 350));
      }
      await runDiagnosisOnSamples(batch, "LIVE PLATFORM TELEMETRY (:8006/snapshot)");
    } catch (err: any) {
      setDiagError(err.message);
      setDiagBusy(false);
    }
  };

  const handleRunFixtureSample = async (kind: "known" | "unknown") => {
    const fixId = kind === "known" ? `FIXTURE_KNOWN_${Date.now().toString(36).toUpperCase()}` : `FIXTURE_UNK_${Date.now().toString(36).toUpperCase()}`;
    setActiveExperimentId(fixId);
    if (kind === "known") {
      await runDiagnosisOnSamples(
        KNOWN_FIXTURE_SAMPLES,
        "EVALUATION FIXTURE (NOT LIVE TELEMETRY) — Known Pair Fault"
      );
    } else {
      await runDiagnosisOnSamples(
        UNKNOWN_FIXTURE_SAMPLES,
        "EVALUATION FIXTURE (NOT LIVE TELEMETRY) — Unknown Fault"
      );
    }
  };

  const handleRunFullLivePipeline = async () => {
    setPipelineBusy(true);
    const runExp = experiments.find((e) => e.status === "RUNNING");
    const unifiedId = runExp ? runExp.experiment_id : `LIVE_RUN_${Date.now().toString(36).toUpperCase()}`;
    setActiveExperimentId(unifiedId);
    try {
      const batch: TelemetrySample[] = [];
      for (let i = 0; i < 3; i++) {
        const [snap, bm] = await Promise.all([
          api.getTelemetrySnapshot(),
          api.getBrokerMetrics().catch(() => null),
        ]);
        batch.push(snapshotToSample(snap, bm));
        if (i < 2) await new Promise((res) => setTimeout(res, 300));
      }
      setCapturedSamples(batch);
      setSampleSourceLabel(
        runExp ? `LIVE EXPERIMENT (${runExp.experiment_id})` : "LIVE OPERATIONAL TELEMETRY (Baseline)"
      );
      const [d, v] = await Promise.all([api.diagnose(batch), api.diagnoseVerified(batch)]);
      setDiagnosis(d);
      setVerified(v);
      const bestFp = v.conformal_scores?.length
        ? [...v.conformal_scores].sort((a, b) => a.nonconformity_score - b.nonconformity_score)[0]
        : null;
      updateTimeline(
        "Phase 3: Learned Twin Fingerprint",
        "completed",
        bestFp
          ? `${d.model_version} · min Mahalanobis=${bestFp.hypothesis_id} (d=${bestFp.nonconformity_score.toFixed(2)})`
          : `${d.model_version} · cov ${(d.observation_coverage * 100).toFixed(0)}%`,
        unifiedId
      );
      updateTimeline("Phase 4: Bayesian Differential Diagnosis", "completed", `Top: ${d.leading_hypothesis} (${(d.leading_posterior * 100).toFixed(1)}%)`, unifiedId);
      updateTimeline(
        "Phase 5: Conformal-Style Abstention",
        v.decision_status === "ACCEPTED_KNOWN_DIAGNOSIS" ? "completed" : "rejected",
        `${v.decision_status}: [${v.prediction_set.join(", ") || "∅"}]`,
        unifiedId
      );

      const invRes = await api.runInvestigation(batch, "cost_aware_ig", 4);
      setInvestigation(invRes);
      const liveRoBroker = await api.executeQuery("Q_BROKER_QUEUE").catch(() => null);
      const invDeltaH = Number(invRes.initial_entropy ?? 0) - Number(invRes.final_entropy ?? 0);
      updateTimeline(
        "Phase 6: Information-Gain Investigation",
        "completed",
        `${invRes.queries_executed} adaptive queries, ΔH=${invDeltaH.toFixed(3)} nats` +
          (liveRoBroker?.value !== undefined ? ` · RO Q_BROKER_QUEUE=${liveRoBroker.value}` : ""),
        unifiedId
      );

      const cleanId = unifiedId.replace(/[^A-Za-z0-9_]/g, "_").toUpperCase().slice(0, 22);
      const evRecords = [
        {
          evidence_id: `EVD_${cleanId}_01`,
          investigation_id: unifiedId,
          query_id: "Q_BROKER_QUEUE",
          source_service: "broker",
          source_id: "broker-01",
          metric_name: "pending_count",
          target_feature_name: "broker_pending_count__mean",
          value: liveRoBroker?.value ?? batch[batch.length - 1].broker_pending_count ?? 0.0,
          observation_timestamp: liveRoBroker?.observation_timestamp || new Date().toISOString(),
          overlap_group: "broker_queue",
        },
      ];
      const manifest = await api.commitEvidence(unifiedId, evRecords);
      const fvForVerify = d.feature_vector || samplesToFeatureVector(batch, d.observation_coverage);
      const verRep = await api.verifyEvidence({
        investigation_id: unifiedId,
        diagnosis_response: v,
        feature_vector: fvForVerify,
        evidence_records: evRecords,
        manifest,
      });
      setVerification(verRep);
      updateTimeline(
        "Phase 7: Evidence-ID Verification",
        verRep.gate_decision === "VERIFIED_DIAGNOSIS" ? "completed" : "rejected",
        `${verRep.gate_decision} (id=${verRep.id_validation?.valid}, int=${verRep.integrity_validation?.valid})`,
        unifiedId
      );

      const targetHyp = v.accepted_hypothesis || d.leading_hypothesis || "broker_backlog";
      const cfRep = await api.rehearseIntervention({
        investigation_id: unifiedId,
        diagnosed_hypothesis: targetHyp,
        diagnosis_status: v.decision_status,
        evidence_gate_decision: verRep.gate_decision,
        evidence_records: evRecords,
        manifest,
        intervention_id: targetHyp.startsWith("PAIR::") ? "INT_MULTI_COMPONENT_FIX" : "INT_INCREASE_BROKER_DRAIN",
        seed: 8801,
        n_repetitions: 10,
      });
      setRehearsal(cfRep);
      updateTimeline(
        "Phase 8: Counterfactual Fix Rehearsal",
        cfRep.decision === "REHEARSAL_APPROVED" ? "completed" : "rejected",
        `${cfRep.decision}: ${cfRep.decision_rationale.slice(0, 90)}`,
        unifiedId
      );
    } catch (err: any) {
      setDiagError(err.message);
    } finally {
      setPipelineBusy(false);
    }
  };

  const handleRunInvestigation = async (policy: string) => {
    setInvBusy(true);
    try {
      const res = await api.runInvestigation(capturedSamples, policy, 4);
      setInvestigation(res);
      const deltaH = Number(res.initial_entropy ?? 0) - Number(res.final_entropy ?? 0);
      updateTimeline(
        "Phase 6: Information-Gain Investigation",
        "completed",
        `${res.queries_executed} queries, ΔH=${deltaH.toFixed(3)} nats`,
        activeExperimentId
      );
    } finally {
      setInvBusy(false);
    }
  };

  const handleRunVerification = async () => {
    if (!verified || !diagnosis?.feature_vector) {
      setEvError("Run Diagnosis first so a verified diagnosis and feature vector are available.");
      return;
    }
    setEvBusy(true);
    setEvError(null);
    setTamperedCheck(null);
    try {
      const invId = activeExperimentId || `inv_ui_${Date.now()}`;
      const now = new Date().toISOString();
      const fv = diagnosis.feature_vector.values;
      const cleanId = invId.replace(/[^A-Za-z0-9_]/g, "_").toUpperCase().slice(0, 22);
      const evRecords = [
        {
          evidence_id: `EVD_${cleanId}_01`,
          investigation_id: invId,
          query_id: "Q_BROKER_QUEUE",
          source_service: "broker",
          source_id: "broker-01",
          metric_name: "pending_count",
          target_feature_name: "broker_pending_count__mean",
          value: fv.broker_pending_count__mean ?? 0.0,
          observation_timestamp: now,
          overlap_group: "broker_queue",
        },
        {
          evidence_id: `EVD_${cleanId}_02`,
          investigation_id: invId,
          query_id: "Q_VALIDATOR_ERR",
          source_service: "schema_validator",
          source_id: "schema_validator-01",
          metric_name: "error_rate",
          target_feature_name: "validator_error_rate__mean",
          value: fv.validator_error_rate__mean ?? 0.0,
          observation_timestamp: now,
          overlap_group: "validator_err",
        },
      ];
      const manifest = await api.commitEvidence(invId, evRecords);
      const report = await api.verifyEvidence({
        investigation_id: invId,
        diagnosis_response: verified,
        feature_vector: diagnosis.feature_vector,
        evidence_records: evRecords,
        manifest,
      });
      setVerification(report);
      updateTimeline(
        "Phase 7: Evidence-ID Verification",
        report.gate_decision === "VERIFIED_DIAGNOSIS" ? "completed" : "rejected",
        `${report.gate_decision} (id=${report.id_validation?.valid}, int=${report.integrity_validation?.valid})`,
        invId
      );
    } catch (err: any) {
      setEvError(err.message);
      updateTimeline("Phase 7 Evidence Verification", "failed", err.message);
    } finally {
      setEvBusy(false);
    }
  };

  const handleTestTamperedManifest = async () => {
    if (!verification?.manifest) return;
    setEvBusy(true);
    try {
      const invId = verification.investigation_id;
      const tampered = { ...verification.manifest, manifest_hash: "0".repeat(64) };
      const res = await fetch("/api/evidence/verify-commitment", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          evidence_records: [],
          manifest: tampered,
        }),
      }).then((r) => r.json());
      setTamperedCheck(res);
      updateTimeline(
        "Phase 7 Evidence Verification",
        "rejected",
        `Tamper test on ${invId}: valid=${res.valid}`,
        invId
      );
    } finally {
      setEvBusy(false);
    }
  };

  const handleRehearse = async (interventionId: string, params: Record<string, number>) => {
    setCfBusy(true);
    setCfError(null);
    try {
      const invId = verification?.investigation_id || `inv_cf_${Date.now()}`;
      const diagHyp = verified?.accepted_hypothesis || diagnosis?.leading_hypothesis || "broker_backlog";
      const now = new Date().toISOString();
      const cleanId = invId.replace(/[^A-Za-z0-9_]/g, "_").toUpperCase().slice(0, 22);
      const evRecords = [
        {
          evidence_id: `EVD_${cleanId}_01`,
          investigation_id: invId,
          query_id: "Q_BROKER_QUEUE",
          source_service: "broker",
          source_id: "broker-01",
          metric_name: "pending_count",
          target_feature_name: "broker_pending_count__mean",
          value: diagnosis?.feature_vector?.values?.broker_pending_count__mean ?? 1.0,
          observation_timestamp: now,
          overlap_group: "broker_queue",
        },
      ];
      const manifest = verification?.manifest || (await api.commitEvidence(invId, evRecords));
      const rep = await api.rehearseIntervention({
        investigation_id: invId,
        diagnosed_hypothesis: diagHyp,
        diagnosis_status: verified?.decision_status || "ACCEPTED_KNOWN_DIAGNOSIS",
        evidence_gate_decision: verification?.gate_decision || "VERIFIED_DIAGNOSIS",
        evidence_records: evRecords,
        manifest,
        intervention_id: interventionId,
        intervention_parameters: params,
        seed: 8801,
        n_repetitions: 10,
      });
      setRehearsal(rep);
      updateTimeline(
        "Phase 8 Counterfactual Rehearsal",
        rep.decision === "REHEARSAL_APPROVED" ? "completed" : "rejected",
        `${rep.decision} (${rep.intervention_id})`,
        rep.experiment_id
      );
    } catch (err: any) {
      setCfError(err.message);
      updateTimeline("Phase 8 Counterfactual Rehearsal", "failed", err.message);
    } finally {
      setCfBusy(false);
    }
  };

  const navGroups: Array<{
    group: string;
    items: Array<{ id: TabId; label: string; subtitle: string; icon: React.ReactNode }>;
  }> = [
    {
      group: "Intelligence & Workflow",
      items: [
        { id: "agentic", label: "Live Agentic Workflow", subtitle: "8-agent Ollama orchestration, SSE trace & deterministic gates", icon: <Bot size={15} /> },
        { id: "overview", label: "Operations Overview", subtitle: "Live platform telemetry, diagnostic KPIs & pipeline state", icon: <LayoutDashboard size={15} /> },
        { id: "diagnosis", label: "Diagnostic Intelligence", subtitle: "Phases 3–5 twin fingerprints, Bayesian ranking & conformal gate", icon: <Brain size={15} /> },
        { id: "duel", label: "Hypothesis Duel", subtitle: "Competing hypotheses, supporting/missing evidence & next-best query", icon: <Scale size={15} /> },
      ],
    },
    {
      group: "Assurance & Governance",
      items: [
        { id: "arena", label: "Assurance Arena", subtitle: "Matched-seed CRN tournament, Pareto trade-offs & rollback sim", icon: <Swords size={15} /> },
        { id: "approval", label: "Remediation & Approval", subtitle: "21-field package, SHA-256 passport & human gate (NOT_EXECUTED)", icon: <ClipboardCheck size={15} /> },
        { id: "evidence", label: "Evidence Verification", subtitle: "Phase 7 provenance, SHA-256 manifests & leave-one-out necessity", icon: <ShieldCheck size={15} /> },
        { id: "counterfactual", label: "Counterfactual Rehearsal", subtitle: "Phase 8 isolated CRN twin intervention verification", icon: <CheckCircle2 size={15} /> },
      ],
    },
    {
      group: "Operations & Topology",
      items: [
        { id: "blast", label: "Blast Radius", subtitle: "Service dependency topology, observed metrics & unmodeled scope", icon: <Network size={15} /> },
        { id: "live", label: "Live Operations", subtitle: "Telemetry inspection, shipment lifecycle & fault controller", icon: <Activity size={15} /> },
        { id: "investigation", label: "Investigation Planner", subtitle: "Phase 6 EIG read-only connector execution", icon: <Search size={15} /> },
        { id: "timeline", label: "End-to-End Timeline", subtitle: "Chronological execution trace across Phases 1–8", icon: <GitBranch size={15} /> },
      ],
    },
  ];
  const allNavItems = navGroups.flatMap((g) => g.items);
  const currentNav = allNavItems.find((n) => n.id === tab);

  const latestSample = history.length > 0 ? history[history.length - 1] : null;
  const servicesUp = Object.values(snapshot?.services_health || {}).filter((s) => s.status === "UP").length;
  const servicesTotal = Object.keys(snapshot?.services_health || {}).length;

  return (
    <div className="layout">
      <div
        className={`sidebar-backdrop ${sidebarOpen ? "open" : ""}`}
        onClick={() => setSidebarOpen(false)}
      />
      <aside className={`sidebar ${sidebarOpen ? "open" : ""}`}>
        <div className="brand">
          <div className="brand-mark">TW</div>
          <div>
            <div className="brand-title">
              TRACEWISE <span className="brand-version">3.0</span>
            </div>
            <div className="brand-sub">Operational RCA &amp; Assurance</div>
          </div>
        </div>

        {navGroups.map((grp) => (
          <div key={grp.group} className="nav-group">
            <div className="nav-group-label">{grp.group}</div>
            {grp.items.map((item) => (
              <button
                key={item.id}
                className={`nav-item ${tab === item.id ? "active" : ""}`}
                onClick={() => {
                  setTab(item.id);
                  setSidebarOpen(false);
                }}
              >
                {item.icon}
                <span>{item.label}</span>
              </button>
            ))}
          </div>
        ))}

        <div className="sidebar-footer">
          <div className="sidebar-footer-row">
            <span><span className="sidebar-dot" />Platform Core</span>
            <span className="mono">{servicesTotal ? `${servicesUp}/${servicesTotal} UP` : "—"}</span>
          </div>
          <div className="sidebar-footer-row">
            <span>Primary LLM</span>
            <span className="mono" style={{ color: "var(--amber-500)" }}>qwen2.5:3b</span>
          </div>
          <div className="sidebar-footer-row">
            <span>Safety Policy</span>
            <span className="mono">NOT_EXECUTED</span>
          </div>
        </div>
      </aside>

      <div className="main">
        <header className="topbar">
          <div className="topbar-title-row">
            <button
              className="btn mobile-menu-btn"
              onClick={() => setSidebarOpen((o) => !o)}
              aria-label="Toggle navigation"
            >
              <Menu size={16} />
            </button>
            <div className="topbar-accent-pip" />
            <div>
              <div className="topbar-title">{currentNav?.label}</div>
              <div className="topbar-sub">{currentNav?.subtitle}</div>
            </div>
          </div>
          <div className="topbar-actions">
            <span className={`badge ${pollError ? "badge-err" : polling ? "badge-ok" : "badge-warn"}`}>
              {pollError ? "API OFFLINE" : polling ? "LIVE · 3s" : "PAUSED"}
            </span>
            <span className="badge badge-neutral mono">127.0.0.1:8001–8020</span>
            <button className="btn" onClick={() => setPolling((p) => !p)}>
              {polling ? "Pause Polling" : "Resume Polling"}
            </button>
            <button className="btn" onClick={refreshLive}>
              <RefreshCw size={13} /> Refresh
            </button>
          </div>
        </header>

        <main className="content" key={tab}>
          {pollError && (
            <div className="alert alert-err">
              <strong>Backend Connection Error:</strong> {pollError}
            </div>
          )}

          {tab === "agentic" && (
            <AgenticWorkflowView
              activeExperiments={experiments}
              controllerToken={controllerToken}
              knownFixtureSamples={KNOWN_FIXTURE_SAMPLES}
              onRefreshFaults={refreshFaults}
            />
          )}
          {tab === "overview" && (
            <OverviewView
              snapshot={snapshot}
              history={history}
              shipments={shipments}
              experiments={experiments}
              serviceHealthExtra={serviceHealthExtra}
              activeExperimentId={activeExperimentId}
              sampleSourceLabel={sampleSourceLabel}
              diagnosis={diagnosis}
              verified={verified}
              investigation={investigation}
              verification={verification}
              rehearsal={rehearsal}
              timeline={timeline}
              pipelineBusy={pipelineBusy}
              onRunFullLivePipeline={handleRunFullLivePipeline}
            />
          )}
          {tab === "live" && (
            <LiveOperationsView
              snapshot={snapshot}
              latestSample={latestSample}
              shipments={shipments}
              faultCatalogue={faultCatalogue}
              experiments={experiments}
              controllerToken={controllerToken}
              onTokenChange={setControllerToken}
              onRefreshFaults={refreshFaults}
              onTimelineUpdate={updateTimeline}
            />
          )}
          {tab === "diagnosis" && (
            <DiagnosisView
              capturedSamples={capturedSamples}
              sampleSourceLabel={sampleSourceLabel}
              diagnosis={diagnosis}
              verified={verified}
              busy={diagBusy}
              error={diagError}
              onCaptureAndDiagnoseLive={handleCaptureAndDiagnoseLive}
              onRunFixtureSample={handleRunFixtureSample}
            />
          )}
          {tab === "investigation" && (
            <InvestigationView
              queryCatalogue={queryCatalogue}
              capturedSamples={capturedSamples}
              investigation={investigation}
              onRunInvestigation={handleRunInvestigation}
              busy={invBusy}
            />
          )}
          {tab === "evidence" && (
            <EvidenceView
              verification={verification}
              tamperedCheck={tamperedCheck}
              busy={evBusy}
              error={evError}
              onRunVerification={handleRunVerification}
              onTestTamperedManifest={handleTestTamperedManifest}
            />
          )}
          {tab === "counterfactual" && (
            <CounterfactualView
              interventions={interventions}
              rehearsal={rehearsal}
              diagnosedHypothesis={
                verified?.accepted_hypothesis || diagnosis?.leading_hypothesis || "broker_backlog"
              }
              busy={cfBusy}
              error={cfError}
              onRehearse={handleRehearse}
            />
          )}
          {tab === "arena" && <ArenaView />}
          {tab === "duel" && (
            <HypothesisDuelView
              capturedSamples={capturedSamples}
              sampleSourceLabel={sampleSourceLabel}
              diagnosis={diagnosis}
              verified={verified}
            />
          )}
          {tab === "blast" && (
            <BlastRadiusView
              snapshot={snapshot}
              shipmentsCount={shipments.length}
              activeHypothesis={verified?.accepted_hypothesis || diagnosis?.leading_hypothesis || null}
            />
          )}
          {tab === "approval" && <ApprovalPackageView />}
          {tab === "timeline" && <TimelineView items={timeline} />}
        </main>
      </div>
    </div>
  );
}
