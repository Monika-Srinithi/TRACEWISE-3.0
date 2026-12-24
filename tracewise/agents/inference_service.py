"""FastAPI service with SSE streaming and workflow control for TRACEWISE 3.0 Agents."""

from __future__ import annotations

import asyncio
import json
from typing import Any, Dict, List, Optional

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse

from tracewise.agents.config import AgentOrchestratorConfig, DEFAULT_AGENT_CONFIG
from tracewise.agents.orchestrator import AgentOrchestrator
from tracewise.agents.schemas import StartWorkflowRequest, WorkflowRun


def create_app(config: Optional[AgentOrchestratorConfig] = None) -> FastAPI:
    cfg = config or DEFAULT_AGENT_CONFIG
    orchestrator = AgentOrchestrator(config=cfg)

    app = FastAPI(
        title="TRACEWISE 3.0 Live Agentic Orchestration Service",
        version=cfg.orchestrator_version,
    )
    app.state.orchestrator = orchestrator

    @app.get("/agents/health")
    async def health() -> Dict[str, Any]:
        ollama_models: List[str] = []
        ollama_ok = False
        try:
            async with httpx.AsyncClient(timeout=2.0) as client:
                r = await client.get(f"{cfg.ollama_url}/api/tags")
                if r.status_code == 200:
                    ollama_ok = True
                    ollama_models = [m["name"] for m in r.json().get("models", [])]
        except Exception:
            pass
        return {
            "status": "healthy" if ollama_ok else "degraded",
            "service": "agent_orchestrator",
            "ollama_connected": ollama_ok,
            "installed_models": ollama_models,
            "default_model": cfg.default_model,
        }

    @app.post("/agents/workflows/start", response_model=WorkflowRun)
    async def start_workflow(req: StartWorkflowRequest) -> WorkflowRun:
        return await orchestrator.start_workflow(req)

    @app.get("/agents/workflows", response_model=List[WorkflowRun])
    async def list_workflows(limit: int = 25) -> List[WorkflowRun]:
        return orchestrator.list_runs(limit=limit)

    @app.get("/agents/workflows/{workflow_id}", response_model=WorkflowRun)
    async def get_workflow(workflow_id: str) -> WorkflowRun:
        run = orchestrator.get_run(workflow_id)
        if run is None:
            raise HTTPException(status_code=404, detail=f"Workflow {workflow_id} not found")
        return run

    @app.post("/agents/workflows/{workflow_id}/pause", response_model=WorkflowRun)
    async def pause_workflow(workflow_id: str) -> WorkflowRun:
        try:
            return orchestrator.pause_workflow(workflow_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/agents/workflows/{workflow_id}/resume", response_model=WorkflowRun)
    async def resume_workflow(workflow_id: str) -> WorkflowRun:
        try:
            return orchestrator.resume_workflow(workflow_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/agents/workflows/{workflow_id}/cancel", response_model=WorkflowRun)
    async def cancel_workflow(workflow_id: str) -> WorkflowRun:
        try:
            return orchestrator.cancel_workflow(workflow_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/agents/workflows/{workflow_id}/stream")
    async def stream_workflow(workflow_id: str) -> StreamingResponse:
        ctx = orchestrator.contexts.get(workflow_id)
        if ctx is None:
            run = orchestrator.get_run(workflow_id)
            if run is None:
                raise HTTPException(status_code=404, detail=f"Workflow {workflow_id} not found")

            async def _static_gen():
                yield f"data: {json.dumps({'event_type': 'snapshot', 'workflow': run.model_dump()})}\n\n"

            return StreamingResponse(_static_gen(), media_type="text/event-stream")

        queue: asyncio.Queue = asyncio.Queue()
        ctx.subscribers.append(queue)

        async def _event_gen():
            try:
                yield f"data: {json.dumps({'event_type': 'snapshot', 'workflow': ctx.run.model_dump()})}\n\n"
                while True:
                    if ctx.run.status.value in ("completed", "failed", "cancelled") and queue.empty():
                        break
                    try:
                        ev = await asyncio.wait_for(queue.get(), timeout=15.0)
                        yield f"data: {json.dumps({'event_type': ev.event_type, 'event': ev.model_dump(), 'workflow': ctx.run.model_dump()})}\n\n"
                    except asyncio.TimeoutError:
                        yield ": keepalive\n\n"
            finally:
                if queue in ctx.subscribers:
                    ctx.subscribers.remove(queue)

        return StreamingResponse(_event_gen(), media_type="text/event-stream")

    return app
