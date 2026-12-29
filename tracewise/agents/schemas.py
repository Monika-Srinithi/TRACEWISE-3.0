"""Typed Pydantic schemas for live multi-agent orchestration, SSE events, and tool logs."""

from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


class AgentStatus(str, Enum):
    WAITING = "waiting"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    REJECTED = "rejected"
    PAUSED = "paused"
    CANCELLED = "cancelled"


class WorkflowStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ToolCallRecord(BaseModel):
    tool_name: str
    endpoint: str
    method: str = "GET"
    request_summary: Dict[str, Any] = Field(default_factory=dict)
    response_summary: Dict[str, Any] = Field(default_factory=dict)
    status_code: Optional[int] = None
    duration_ms: float = 0.0
    timestamp: str
    error: Optional[str] = None


class AgentMessage(BaseModel):
    message_id: str
    workflow_id: str
    experiment_id: str
    sender: str
    receiver: str
    content: str
    evidence_refs: List[str] = Field(default_factory=list)
    timestamp: str


class AgentExecutionState(BaseModel):
    agent_id: str
    agent_name: str
    role: str
    dependencies: List[str] = Field(default_factory=list)
    status: AgentStatus = AgentStatus.WAITING
    current_task: str = "Waiting for upstream dependencies"
    model_used: Optional[str] = None
    llm_request_prompt: Optional[str] = None
    llm_response_text: Optional[str] = None
    tool_calls: List[ToolCallRecord] = Field(default_factory=list)
    structured_output: Dict[str, Any] = Field(default_factory=dict)
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    duration_ms: Optional[float] = None
    error: Optional[str] = None


class WorkflowEvent(BaseModel):
    event_id: str
    workflow_id: str
    experiment_id: str
    event_type: str
    agent_id: Optional[str] = None
    message: str
    payload: Dict[str, Any] = Field(default_factory=dict)
    timestamp: str


class FinalAgentDecision(BaseModel):
    verdict: Literal["ACCEPT", "ABSTAIN", "REJECT", "UNSAFE"]
    leading_hypothesis: Optional[str] = None
    accepted_hypothesis: Optional[str] = None
    bayesian_posterior: float = 0.0
    conformal_decision: str
    conformal_prediction_set: List[str] = Field(default_factory=list)
    evidence_gate_decision: str
    counterfactual_decision: str
    counterfactual_safety_verdict: Optional[str] = None
    supporting_evidence: List[str] = Field(default_factory=list)
    contradictory_or_missing_evidence: List[str] = Field(default_factory=list)
    limitations: List[str] = Field(default_factory=list)
    summary: str
    approval_package_id: Optional[str] = None
    approval_status: Optional[str] = None
    execution_status: Literal["NOT_EXECUTED"] = "NOT_EXECUTED"


class WorkflowRun(BaseModel):
    workflow_id: str
    experiment_id: str
    data_source: Literal["LIVE_OPERATIONAL", "EVALUATION_FIXTURE"] = "LIVE_OPERATIONAL"
    status: WorkflowStatus = WorkflowStatus.PENDING
    model_name: str
    created_at: str
    updated_at: str
    completed_at: Optional[str] = None
    agents: Dict[str, AgentExecutionState] = Field(default_factory=dict)
    messages: List[AgentMessage] = Field(default_factory=list)
    events: List[WorkflowEvent] = Field(default_factory=list)
    final_decision: Optional[FinalAgentDecision] = None
    approval_package: Optional[Dict[str, Any]] = None
    error: Optional[str] = None


class StartWorkflowRequest(BaseModel):
    experiment_id: Optional[str] = None
    data_source: Literal["LIVE_OPERATIONAL", "EVALUATION_FIXTURE"] = "LIVE_OPERATIONAL"
    fixture_samples: Optional[List[Dict[str, Any]]] = None
    model_name: Optional[str] = None
    controller_token: Optional[str] = None
