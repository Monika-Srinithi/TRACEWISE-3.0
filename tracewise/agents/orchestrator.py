"""Real-time 8-agent orchestration engine with SSE streaming, pause/resume/cancel, and SQLite persistence."""

from __future__ import annotations

import asyncio
import json
import re
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from tracewise.agents.config import AgentOrchestratorConfig, DEFAULT_AGENT_CONFIG
from tracewise.agents.ollama_client import ensure_ollama_model_ready, invoke_ollama_json
from tracewise.agents.persistence import WorkflowHistoryStore
from tracewise.agents.schemas import (
    AgentExecutionState,
    AgentMessage,
    AgentStatus,
    FinalAgentDecision,
    StartWorkflowRequest,
    ToolCallRecord,
    WorkflowEvent,
    WorkflowRun,
    WorkflowStatus,
)
from tracewise.agents.tools import (
    build_feature_vector_from_samples,
    call_json_tool,
    snapshot_to_sample,
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


AGENT_SPECS = [
    ("orchestrator_agent", "Orchestrator Agent", "Workflow & Experiment Coordinator", []),
    ("telemetry_analyst", "Telemetry Analyst Agent", "Live Operational Telemetry & Anomaly Analyst", ["orchestrator_agent"]),
    ("twin_analyst", "Twin Analysis Agent", "Phase 3 Learned Twin Fingerprint Interpreter", ["telemetry_analyst"]),
    ("diagnosis_agent", "Root Cause Diagnosis Agent", "Phase 4 Bayesian & Phase 5 Conformal Analyst", ["twin_analyst"]),
    ("investigation_agent", "Investigation Agent", "Phase 6 EIG & Read-Only Query Specialist", ["diagnosis_agent"]),
    ("evidence_auditor", "Evidence Auditor Agent", "Phase 7 Provenance, SHA-256 & Necessity Auditor", ["investigation_agent"]),
    ("counterfactual_safety", "Counterfactual Safety Agent", "Phase 8 Isolated Twin Fix Rehearsal Specialist", ["evidence_auditor"]),
    ("decision_coordinator", "Decision Coordinator Agent", "Authoritative Gate Summarizer", ["counterfactual_safety"]),
]


class _LiveContext:
    def __init__(self, run: WorkflowRun) -> None:
        self.run = run
        self.pause_event = asyncio.Event()
        self.pause_event.set()
        self.cancel_requested = False
        self.subscribers: List[asyncio.Queue] = []
        self.task: Optional[asyncio.Task] = None


class AgentOrchestrator:
    """Manages isolated multi-agent workflows backed by local Ollama & Phase 1-8 APIs."""

    def __init__(self, config: AgentOrchestratorConfig = DEFAULT_AGENT_CONFIG) -> None:
        self.config = config
        self.store = WorkflowHistoryStore(config.db_path)
        self.contexts: Dict[str, _LiveContext] = {}

    def _emit(
        self,
        ctx: _LiveContext,
        event_type: str,
        message: str,
        *,
        agent_id: Optional[str] = None,
        payload: Optional[Dict[str, Any]] = None,
    ) -> None:
        now = _utc_now()
        ev = WorkflowEvent(
            event_id=f"evt_{uuid.uuid4().hex[:10]}",
            workflow_id=ctx.run.workflow_id,
            experiment_id=ctx.run.experiment_id,
            event_type=event_type,
            agent_id=agent_id,
            message=message,
            payload=payload or {},
            timestamp=now,
        )
        ctx.run.events.append(ev)
        ctx.run.updated_at = now
        self.store.save_run(ctx.run)
        for q in list(ctx.subscribers):
            q.put_nowait(ev)

    def _post_message(
        self,
        ctx: _LiveContext,
        sender: str,
        receiver: str,
        content: str,
        evidence_refs: Optional[List[str]] = None,
    ) -> None:
        msg = AgentMessage(
            message_id=f"msg_{uuid.uuid4().hex[:10]}",
            workflow_id=ctx.run.workflow_id,
            experiment_id=ctx.run.experiment_id,
            sender=sender,
            receiver=receiver,
            content=content,
            evidence_refs=evidence_refs or [],
            timestamp=_utc_now(),
        )
        ctx.run.messages.append(msg)
        self._emit(
            ctx,
            "agent_message",
            f"{sender} → {receiver}: {content}",
            agent_id=sender,
            payload=msg.model_dump(),
        )

    async def _check_controls(self, ctx: _LiveContext, agent_id: str) -> None:
        if ctx.cancel_requested:
            raise asyncio.CancelledError("Workflow cancelled by operator")
        if not ctx.pause_event.is_set():
            ctx.run.agents[agent_id].status = AgentStatus.PAUSED
            self._emit(ctx, "agent_paused", f"{agent_id} paused", agent_id=agent_id)
            await ctx.pause_event.wait()
            if ctx.cancel_requested:
                raise asyncio.CancelledError("Workflow cancelled while paused")
            ctx.run.agents[agent_id].status = AgentStatus.RUNNING
            self._emit(ctx, "agent_resumed", f"{agent_id} resumed", agent_id=agent_id)

    async def _run_llm(
        self,
        ctx: _LiveContext,
        agent: AgentExecutionState,
        system_prompt: str,
        user_data: Dict[str, Any],
    ) -> Dict[str, Any]:
        prompt_str = json.dumps(user_data, default=str)[:1800]
        agent.model_used = ctx.run.model_name
        agent.llm_request_prompt = prompt_str
        parsed, raw_text, dur_ms = await invoke_ollama_json(
            ollama_url=self.config.ollama_url,
            model_name=ctx.run.model_name,
            system_prompt=system_prompt,
            user_prompt=prompt_str,
            timeout_sec=self.config.ollama_timeout_sec,
        )
        agent.llm_response_text = raw_text
        self._emit(
            ctx,
            "llm_invoked",
            f"{agent.agent_name} received response from {ctx.run.model_name} ({dur_ms} ms)",
            agent_id=agent.agent_id,
            payload={"model": ctx.run.model_name, "duration_ms": dur_ms, "parsed": parsed},
        )
        return parsed

    def get_run(self, workflow_id: str) -> Optional[WorkflowRun]:
        if workflow_id in self.contexts:
            return self.contexts[workflow_id].run
        return self.store.get_run(workflow_id)

    def list_runs(self, limit: int = 25) -> List[WorkflowRun]:
        return self.store.list_runs(limit=limit)

    async def start_workflow(self, req: StartWorkflowRequest) -> WorkflowRun:
        wf_id = f"WF_{uuid.uuid4().hex[:10].upper()}"
        exp_id = req.experiment_id or f"EXP_AGT_{uuid.uuid4().hex[:8].upper()}"
        model_name = req.model_name or self.config.default_model
        now = _utc_now()

        agents = {
            aid: AgentExecutionState(
                agent_id=aid,
                agent_name=name,
                role=role,
                dependencies=deps,
            )
            for aid, name, role, deps in AGENT_SPECS
        }
        run = WorkflowRun(
            workflow_id=wf_id,
            experiment_id=exp_id,
            data_source=req.data_source,
            status=WorkflowStatus.RUNNING,
            model_name=model_name,
            created_at=now,
            updated_at=now,
            agents=agents,
        )
        ctx = _LiveContext(run)
        self.contexts[wf_id] = ctx
        self.store.save_run(run)
        self._emit(ctx, "workflow_started", f"Started workflow {wf_id} for {exp_id} using {model_name}")
        ctx.task = asyncio.create_task(self._execute_workflow(ctx, req))
        return run

    def pause_workflow(self, workflow_id: str) -> WorkflowRun:
        ctx = self.contexts.get(workflow_id)
        if not ctx or ctx.run.status != WorkflowStatus.RUNNING:
            raise ValueError(f"Workflow {workflow_id} is not running")
        ctx.pause_event.clear()
        ctx.run.status = WorkflowStatus.PAUSED
        self._emit(ctx, "workflow_paused", f"Workflow {workflow_id} paused by operator")
        return ctx.run

    def resume_workflow(self, workflow_id: str) -> WorkflowRun:
        ctx = self.contexts.get(workflow_id)
        if not ctx or ctx.run.status != WorkflowStatus.PAUSED:
            raise ValueError(f"Workflow {workflow_id} is not paused")
        ctx.run.status = WorkflowStatus.RUNNING
        ctx.pause_event.set()
        self._emit(ctx, "workflow_resumed", f"Workflow {workflow_id} resumed by operator")
        return ctx.run

    def cancel_workflow(self, workflow_id: str) -> WorkflowRun:
        ctx = self.contexts.get(workflow_id)
        if not ctx:
            raise ValueError(f"Workflow {workflow_id} is not active")
        ctx.cancel_requested = True
        ctx.pause_event.set()
        if ctx.task and not ctx.task.done():
            ctx.task.cancel()
        ctx.run.status = WorkflowStatus.CANCELLED
        ctx.run.completed_at = _utc_now()
        self._emit(ctx, "workflow_cancelled", f"Workflow {workflow_id} cancelled by operator")
        return ctx.run

    async def _begin_agent(self, ctx: _LiveContext, agent_id: str, task_desc: str) -> AgentExecutionState:
        await self._check_controls(ctx, agent_id)
        ag = ctx.run.agents[agent_id]
        ag.status = AgentStatus.RUNNING
        ag.current_task = task_desc
        ag.started_at = _utc_now()
        self._emit(ctx, "agent_started", f"{ag.agent_name}: {task_desc}", agent_id=agent_id)
        return ag

    def _finish_agent(
        self,
        ctx: _LiveContext,
        ag: AgentExecutionState,
        status: AgentStatus,
        output: Dict[str, Any],
        t0: float,
    ) -> None:
        ag.status = status
        ag.structured_output = output
        ag.completed_at = _utc_now()
        ag.duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        ev_type = "agent_rejected" if status == AgentStatus.REJECTED else "agent_completed"
        self._emit(
            ctx,
            ev_type,
            f"{ag.agent_name} finished with status={status.value} ({ag.duration_ms} ms)",
            agent_id=ag.agent_id,
            payload={"status": status.value, "output": output},
        )

    async def _record_tool(
        self,
        ctx: _LiveContext,
        ag: AgentExecutionState,
        **kwargs: Any,
    ) -> Optional[Any]:
        data, rec = await call_json_tool(**kwargs)
        ag.tool_calls.append(rec)
        self._emit(
            ctx,
            "tool_called",
            f"{ag.agent_name} called {rec.tool_name} ({rec.status_code}, {rec.duration_ms} ms)",
            agent_id=ag.agent_id,
            payload=rec.model_dump(),
        )
        return data

    async def _execute_workflow(self, ctx: _LiveContext, req: StartWorkflowRequest) -> None:
        urls = self.config.service_urls
        token = req.controller_token or self.config.controller_token
        exp_id = ctx.run.experiment_id

        try:
            # 0. Ensure local Ollama model is loaded before timing agents
            ready_info = await ensure_ollama_model_ready(
                ollama_url=self.config.ollama_url,
                model_name=ctx.run.model_name,
            )
            self._emit(
                ctx,
                "model_ready",
                f"Ollama model {ctx.run.model_name} ready (already_loaded={ready_info['already_loaded']}, {ready_info['warmup_ms']} ms)",
                payload=ready_info,
            )

            # 1. Orchestrator Agent
            t0 = time.perf_counter()
            ag1 = await self._begin_agent(ctx, "orchestrator_agent", "Initialize incident context & inspect active faults")
            exps = await self._record_tool(
                ctx,
                ag1,
                tool_name="read_fault_experiments",
                method="GET",
                url=f"{urls['fault_controller']}/experiments",
                headers={"X-Fault-Controller-Token": token},
            )
            running_exps = [e for e in (exps or []) if e.get("status") == "RUNNING"]
            if running_exps and not req.experiment_id:
                exp_id = running_exps[0]["experiment_id"]
                ctx.run.experiment_id = exp_id

            plan_llm = await self._run_llm(
                ctx,
                ag1,
                "You are the TRACEWISE Orchestrator Agent. Summarize the workflow assignment in JSON with keys: incident_context, assigned_pipeline, priority.",
                {"experiment_id": exp_id, "data_source": req.data_source, "running_faults": running_exps[:2]},
            )
            self._finish_agent(ctx, ag1, AgentStatus.COMPLETED, {"experiment_id": exp_id, "running_faults": len(running_exps), "llm": plan_llm}, t0)
            self._post_message(ctx, "orchestrator_agent", "telemetry_analyst", f"Investigate {exp_id} ({req.data_source}); collect read-only telemetry.", [exp_id])

            # 2. Telemetry Analyst Agent
            t0 = time.perf_counter()
            ag2 = await self._begin_agent(ctx, "telemetry_analyst", "Collect operational telemetry & identify anomalies")
            samples: List[Dict[str, Any]] = []
            if req.data_source == "EVALUATION_FIXTURE" and req.fixture_samples:
                samples = req.fixture_samples
            else:
                for i in range(3):
                    snap = await self._record_tool(
                        ctx, ag2, tool_name="read_telemetry_snapshot", method="GET", url=f"{urls['telemetry']}/snapshot?refresh=true"
                    )
                    bm = await self._record_tool(
                        ctx, ag2, tool_name="read_broker_metrics", method="GET", url=f"{urls['broker']}/streams/shipment_events/metrics"
                    )
                    if snap:
                        samples.append(snapshot_to_sample(snap, bm))
                    if i < 2:
                        await asyncio.sleep(0.3)

            if not samples:
                raise RuntimeError("No telemetry samples collected from Phase 1 services.")

            latest = samples[-1]
            anomalies = []
            if (latest.get("broker_pending_count") or 0) > 2:
                anomalies.append(f"broker_pending_count={latest.get('broker_pending_count')}")
            if (latest.get("consumer_latency_p99_ms") or 0) > 500:
                anomalies.append(f"consumer_latency_p99_ms={latest.get('consumer_latency_p99_ms')}")
            if (latest.get("processor_latency_p99_ms") or 0) > 300:
                anomalies.append(f"processor_latency_p99_ms={latest.get('processor_latency_p99_ms')}")
            if (latest.get("validator_error_rate") or 0) > 0.02:
                anomalies.append(f"validator_error_rate={latest.get('validator_error_rate')}")

            tel_llm = await self._run_llm(
                ctx,
                ag2,
                "You are the Telemetry Analyst Agent. Report observed metrics and anomalies strictly from the input JSON. Return JSON with keys: observed_anomalies, summary.",
                {"sample_count": len(samples), "latest_sample": latest, "anomalies": anomalies},
            )
            self._finish_agent(ctx, ag2, AgentStatus.COMPLETED, {"sample_count": len(samples), "anomalies": anomalies, "llm": tel_llm}, t0)
            self._post_message(ctx, "telemetry_analyst", "twin_analyst", f"Collected {len(samples)} samples; anomalies: {anomalies or ['none']}.", [exp_id])

            # 3. Twin Analysis Agent
            t0 = time.perf_counter()
            ag3 = await self._begin_agent(ctx, "twin_analyst", "Evaluate live feature vector against Phase 3 twin fingerprints")
            fv = build_feature_vector_from_samples(samples, coverage=1.0)
            abs_preview = await self._record_tool(
                ctx,
                ag3,
                tool_name="evaluate_twin_mahalanobis",
                method="POST",
                url=f"{urls['abstention']}/diagnose/verified",
                json_body={"samples": samples},
                req_summary={"sample_count": len(samples)},
            )
            scores = sorted((abs_preview or {}).get("conformal_scores", []), key=lambda x: x["nonconformity_score"])
            closest = scores[0] if scores else None
            twin_llm = await self._run_llm(
                ctx,
                ag3,
                "You are the Twin Analysis Agent. Interpret the Phase 3 Mahalanobis distances and model fit honestly. Return JSON with keys: closest_fingerprint, limitation_note, summary.",
                {"closest_3": scores[:3], "coverage": (abs_preview or {}).get("observation_coverage")},
            )
            self._finish_agent(ctx, ag3, AgentStatus.COMPLETED, {"closest_fingerprint": closest, "top_3_distances": scores[:3], "llm": twin_llm}, t0)
            self._post_message(ctx, "twin_analyst", "diagnosis_agent", f"Closest twin fingerprint: {closest['hypothesis_id'] if closest else 'none'} (d={closest['nonconformity_score'] if closest else 'n/a'}).", [exp_id])

            # 4. Root Cause Diagnosis Agent
            t0 = time.perf_counter()
            ag4 = await self._begin_agent(ctx, "diagnosis_agent", "Run Phase 4 Bayesian diagnosis & Phase 5 conformal gate")
            diag_res = await self._record_tool(
                ctx,
                ag4,
                tool_name="run_bayesian_diagnosis",
                method="POST",
                url=f"{urls['diagnosis']}/diagnose",
                json_body={"samples": samples},
                req_summary={"sample_count": len(samples)},
            )
            ver_res = abs_preview or await self._record_tool(
                ctx,
                ag4,
                tool_name="run_conformal_gate",
                method="POST",
                url=f"{urls['abstention']}/diagnose/verified",
                json_body={"samples": samples},
                req_summary={"sample_count": len(samples)},
            )
            dec_status = (ver_res or {}).get("decision_status", "INSUFFICIENT_EVIDENCE")
            diag_llm = await self._run_llm(
                ctx,
                ag4,
                "You are the Root Cause Diagnosis Agent. Explain the Bayesian ranking and conformal gate decision. Never treat posterior alone as proof. Return JSON with keys: leading_hypothesis, conformal_status, rationale.",
                {
                    "leading_hypothesis": (diag_res or {}).get("leading_hypothesis"),
                    "leading_posterior": (diag_res or {}).get("leading_posterior"),
                    "top_3": (diag_res or {}).get("posteriors", [])[:3],
                    "conformal_decision": dec_status,
                    "prediction_set": (ver_res or {}).get("prediction_set", []),
                },
            )
            ag4_status = AgentStatus.COMPLETED if dec_status == "ACCEPTED_KNOWN_DIAGNOSIS" else AgentStatus.REJECTED
            self._finish_agent(
                ctx,
                ag4,
                ag4_status,
                {
                    "leading_hypothesis": (diag_res or {}).get("leading_hypothesis"),
                    "leading_posterior": (diag_res or {}).get("leading_posterior"),
                    "conformal_decision": dec_status,
                    "prediction_set": (ver_res or {}).get("prediction_set", []),
                    "llm": diag_llm,
                },
                t0,
            )
            self._post_message(ctx, "diagnosis_agent", "investigation_agent", f"Phase 4 top={ (diag_res or {}).get('leading_hypothesis') }, Phase 5 gate={dec_status}.", [exp_id])

            # 5. Investigation Agent
            t0 = time.perf_counter()
            ag5 = await self._begin_agent(ctx, "investigation_agent", "Run Phase 6 EIG planner & read-only broker query")
            inv_res = await self._record_tool(
                ctx,
                ag5,
                tool_name="run_eig_investigation",
                method="POST",
                url=f"{urls['investigation']}/investigation/run",
                json_body={"initial_feature_vector": fv, "selection_policy": "cost_aware_ig", "max_steps": 4},
                req_summary={"policy": "cost_aware_ig"},
            )
            ro_obs = await self._record_tool(
                ctx,
                ag5,
                tool_name="execute_ro_broker_query",
                method="POST",
                url=f"{urls['investigation']}/investigation/execute",
                json_body={"query_id": "Q_BROKER_QUEUE"},
                req_summary={"query_id": "Q_BROKER_QUEUE"},
            )
            inv_llm = await self._run_llm(
                ctx,
                ag5,
                "You are the Investigation Agent. Explain why adaptive queries were or were not selected and summarize the read-only Q_BROKER_QUEUE observation. Return JSON with keys: query_selection_reason, ro_observation_summary.",
                {
                    "queries_executed": (inv_res or {}).get("queries_executed"),
                    "stop_reason": (inv_res or {}).get("stop_reason"),
                    "ro_broker_obs": ro_obs,
                },
            )
            self._finish_agent(ctx, ag5, AgentStatus.COMPLETED, {"investigation": inv_res, "ro_broker_obs": ro_obs, "llm": inv_llm}, t0)

            clean_id = re.sub(r"[^A-Za-z0-9_]", "_", exp_id).upper()[:22]
            evd_id = f"EVD_{clean_id}_01"
            self._post_message(ctx, "investigation_agent", "evidence_auditor", f"Forwarding read-only observation {evd_id} (Q_BROKER_QUEUE={ (ro_obs or {}).get('value') }).", [evd_id])

            # 6. Evidence Auditor Agent
            t0 = time.perf_counter()
            ag6 = await self._begin_agent(ctx, "evidence_auditor", "Commit SHA-256 manifest & run Phase 7 verification")
            ev_records = [
                {
                    "evidence_id": evd_id,
                    "investigation_id": exp_id,
                    "query_id": (ro_obs or {}).get("query_id") or "Q_BROKER_QUEUE",
                    "source_service": "broker",
                    "source_id": (ro_obs or {}).get("source_id") or "",
                    "metric_name": (ro_obs or {}).get("metric_name") or "pending_count",
                    "target_feature_name": (ro_obs or {}).get("target_feature_name") or "broker_pending_count__mean",
                    "value": (ro_obs or {}).get("value") if (ro_obs or {}).get("value") is not None else (latest.get("broker_pending_count") or 0.0),
                    "observation_timestamp": (ro_obs or {}).get("observation_timestamp") or _utc_now(),
                    "window_start": (ro_obs or {}).get("window_start"),
                    "window_end": (ro_obs or {}).get("window_end"),
                    "data_version": "1.0",
                    "overlap_group": (ro_obs or {}).get("overlap_group") or "broker_queue",
                }
            ]
            manifest = await self._record_tool(
                ctx,
                ag6,
                tool_name="commit_evidence_manifest",
                method="POST",
                url=f"{urls['evidence']}/evidence/commit",
                json_body={"investigation_id": exp_id, "evidence_records": ev_records},
                req_summary={"investigation_id": exp_id, "record_count": 1},
            )
            ev_report = await self._record_tool(
                ctx,
                ag6,
                tool_name="verify_evidence_gate",
                method="POST",
                url=f"{urls['evidence']}/evidence/verify",
                json_body={
                    "investigation_id": exp_id,
                    "evidence_records": ev_records,
                    "feature_vector": fv,
                    "diagnosis_response": ver_res,
                    "conformal_guarantee_preserved": (inv_res or {}).get("conformal_guarantee_preserved", False),
                    "manifest": manifest,
                },
                req_summary={"investigation_id": exp_id},
            )
            gate_dec = (ev_report or {}).get("gate_decision", "INCONCLUSIVE_VERIFICATION")
            ev_llm = await self._run_llm(
                ctx,
                ag6,
                "You are the Evidence Auditor Agent. Summarize provenance, SHA-256 integrity, and gate decision without overriding it. Return JSON with keys: gate_decision, integrity_summary.",
                {
                    "gate_decision": gate_dec,
                    "integrity_valid": ((ev_report or {}).get("integrity_validation") or {}).get("valid"),
                    "rationale": (ev_report or {}).get("decision_rationale"),
                },
            )
            ag6_status = AgentStatus.COMPLETED if gate_dec == "VERIFIED_DIAGNOSIS" else AgentStatus.REJECTED
            self._finish_agent(ctx, ag6, ag6_status, {"gate_decision": gate_dec, "manifest_hash": (manifest or {}).get("manifest_hash"), "report": ev_report, "llm": ev_llm}, t0)
            self._post_message(ctx, "evidence_auditor", "counterfactual_safety", f"Phase 7 gate={gate_dec}, SHA-256={(manifest or {}).get('manifest_hash', '')[:12]}...", [evd_id])

            # 7. Counterfactual Safety Agent
            t0 = time.perf_counter()
            ag7 = await self._begin_agent(ctx, "counterfactual_safety", "Evaluate proposed fix in isolated Phase 8 counterfactual twin")
            target_hyp = (ver_res or {}).get("accepted_hypothesis") or (diag_res or {}).get("leading_hypothesis") or "broker_backlog"
            int_id = "INT_MULTI_COMPONENT_FIX" if str(target_hyp).startswith("PAIR::") else "INT_INCREASE_BROKER_DRAIN"
            cf_rep = await self._record_tool(
                ctx,
                ag7,
                tool_name="rehearse_counterfactual_fix",
                method="POST",
                url=f"{urls['counterfactual']}/counterfactual/rehearse",
                json_body={
                    "investigation_id": exp_id,
                    "diagnosed_hypothesis": target_hyp,
                    "diagnosis_status": dec_status,
                    "evidence_gate_decision": gate_dec,
                    "evidence_records": ev_records,
                    "manifest": manifest,
                    "intervention_id": int_id,
                    "seed": 8801,
                    "n_repetitions": 10,
                },
                req_summary={"intervention_id": int_id, "hypothesis": target_hyp},
            )
            cf_dec = (cf_rep or {}).get("decision", "UNSUPPORTED_DIAGNOSIS")
            cf_safety = (((cf_rep or {}).get("counterfactual_result") or {}).get("safety_assessment") or {}).get("verdict")
            cf_llm = await self._run_llm(
                ctx,
                ag7,
                "You are the Counterfactual Safety Agent. Summarize the twin rehearsal outcome and safety verdict. Never claim live remediation permission. Return JSON with keys: rehearsal_decision, safety_note.",
                {"decision": cf_dec, "safety_verdict": cf_safety, "rationale": (cf_rep or {}).get("decision_rationale")},
            )
            ag7_status = AgentStatus.COMPLETED if cf_dec == "REHEARSAL_APPROVED" else AgentStatus.REJECTED
            self._finish_agent(ctx, ag7, ag7_status, {"decision": cf_dec, "safety_verdict": cf_safety, "rationale": (cf_rep or {}).get("decision_rationale"), "llm": cf_llm}, t0)
            self._post_message(ctx, "counterfactual_safety", "decision_coordinator", f"Phase 8 rehearsal={cf_dec} (safety={cf_safety or 'N/A'}).", [evd_id])

            # 8. Decision Coordinator Agent (strictly obeys deterministic gates)
            t0 = time.perf_counter()
            ag8 = await self._begin_agent(ctx, "decision_coordinator", "Synthesize authoritative final decision")
            if cf_dec == "UNSAFE_INTERVENTION":
                verdict = "UNSAFE"
            elif dec_status == "ACCEPTED_KNOWN_DIAGNOSIS" and gate_dec == "VERIFIED_DIAGNOSIS" and cf_dec == "REHEARSAL_APPROVED":
                verdict = "ACCEPT"
            elif dec_status in ("AMBIGUOUS_DIAGNOSIS", "UNKNOWN_OR_OUT_OF_MODEL", "INSUFFICIENT_EVIDENCE"):
                verdict = "ABSTAIN"
            else:
                verdict = "REJECT"

            coord_llm = await self._run_llm(
                ctx,
                ag8,
                "You are the Decision Coordinator Agent. Summarize the authoritative deterministic verdict (ACCEPT, ABSTAIN, REJECT, or UNSAFE) and its limitations. Never override the verdict. Return JSON with keys: summary.",
                {"verdict": verdict, "conformal": dec_status, "evidence_gate": gate_dec, "counterfactual": cf_dec},
            )
            final_dec = FinalAgentDecision(
                verdict=verdict,  # type: ignore[arg-type]
                leading_hypothesis=(diag_res or {}).get("leading_hypothesis"),
                accepted_hypothesis=(ver_res or {}).get("accepted_hypothesis"),
                bayesian_posterior=float((diag_res or {}).get("leading_posterior") or 0.0),
                conformal_decision=dec_status,
                conformal_prediction_set=(ver_res or {}).get("prediction_set", []),
                evidence_gate_decision=gate_dec,
                counterfactual_decision=cf_dec,
                counterfactual_safety_verdict=cf_safety,
                supporting_evidence=[f"{evd_id}: Q_BROKER_QUEUE={(ro_obs or {}).get('value')}"],
                contradictory_or_missing_evidence=[
                    f"Phase 5={dec_status}",
                    f"Phase 7={gate_dec}",
                    f"Phase 8={cf_dec}",
                ],
                limitations=[
                    "No autonomous production remediation executed.",
                    "Deterministic safety gates (Phases 5, 7, 8) are authoritative over LLM summaries.",
                ],
                summary=coord_llm.get("summary", f"Authoritative verdict: {verdict}."),
            )
            ctx.run.final_decision = final_dec
            self._finish_agent(ctx, ag8, AgentStatus.COMPLETED, final_dec.model_dump(), t0)
            self._post_message(ctx, "decision_coordinator", "ALL", f"Final authoritative verdict: {verdict}.", [evd_id])

            ctx.run.status = WorkflowStatus.COMPLETED
            ctx.run.completed_at = _utc_now()
            self._emit(ctx, "workflow_completed", f"Workflow {ctx.run.workflow_id} completed with verdict {verdict}")

        except asyncio.CancelledError:
            ctx.run.status = WorkflowStatus.CANCELLED
            ctx.run.completed_at = _utc_now()
            for ag in ctx.run.agents.values():
                if ag.status in (AgentStatus.WAITING, AgentStatus.RUNNING, AgentStatus.PAUSED):
                    ag.status = AgentStatus.CANCELLED
            self.store.save_run(ctx.run)
        except Exception as exc:
            ctx.run.status = WorkflowStatus.FAILED
            ctx.run.error = str(exc)
            ctx.run.completed_at = _utc_now()
            for ag in ctx.run.agents.values():
                if ag.status == AgentStatus.RUNNING:
                    ag.status = AgentStatus.FAILED
                    ag.error = str(exc)
            self._emit(ctx, "workflow_failed", f"Workflow failed: {exc}")
