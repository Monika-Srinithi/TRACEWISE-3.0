"""Genuine local Ollama LLM client with structured JSON output and timing."""

from __future__ import annotations

import json
import time
from typing import Any, Dict, Tuple

import httpx


async def ensure_ollama_model_ready(
    *,
    ollama_url: str,
    model_name: str,
    load_timeout_sec: float = 90.0,
) -> Dict[str, Any]:
    """Check /api/ps for loaded model; if cold, perform a 1-token warmup load."""
    base = ollama_url.rstrip("/")
    t0 = time.perf_counter()
    already_loaded = False
    async with httpx.AsyncClient(timeout=5.0) as client:
        ps = await client.get(f"{base}/api/ps")
        if ps.status_code == 200:
            loaded_names = [m.get("name", "") for m in ps.json().get("models", [])]
            already_loaded = any(name == model_name or name.startswith(f"{model_name}:") for name in loaded_names)

    if already_loaded:
        return {"model": model_name, "already_loaded": True, "warmup_ms": round((time.perf_counter() - t0) * 1000.0, 2)}

    async with httpx.AsyncClient(timeout=load_timeout_sec) as client:
        warm = await client.post(
            f"{base}/api/generate",
            json={
                "model": model_name,
                "prompt": "ready",
                "stream": False,
                "keep_alive": "10m",
                "options": {"num_predict": 1, "temperature": 0.0},
            },
        )
        warm.raise_for_status()

    return {"model": model_name, "already_loaded": False, "warmup_ms": round((time.perf_counter() - t0) * 1000.0, 2)}


async def invoke_ollama_json(
    *,
    ollama_url: str,
    model_name: str,
    system_prompt: str,
    user_prompt: str,
    timeout_sec: float = 45.0,
    max_attempts: int = 2,
) -> Tuple[Dict[str, Any], str, float]:
    """Call local Ollama /api/generate with 1 controlled retry on timeout (no mock fallback)."""
    prompt = f"{system_prompt}\n\nINPUT DATA:\n{user_prompt}\n\nRespond ONLY with valid JSON."
    t0 = time.perf_counter()
    last_exc: Exception | None = None
    data: Dict[str, Any] = {}

    for attempt in range(1, max_attempts + 1):
        try:
            async with httpx.AsyncClient(timeout=timeout_sec) as client:
                resp = await client.post(
                    f"{ollama_url.rstrip('/')}/api/generate",
                    json={
                        "model": model_name,
                        "prompt": prompt,
                        "format": "json",
                        "stream": False,
                        "keep_alive": "10m",
                        "options": {
                            "temperature": 0.1,
                            "num_predict": 220,
                        },
                    },
                )
                resp.raise_for_status()
                data = resp.json()
                last_exc = None
                break
        except (httpx.ReadTimeout, httpx.ConnectTimeout) as exc:
            last_exc = exc
            if attempt >= max_attempts:
                raise

    if last_exc is not None:
        raise last_exc

    duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    raw_text = (data.get("response") or "").strip()
    parsed: Dict[str, Any]
    try:
        parsed = json.loads(raw_text) if raw_text else {}
        if not isinstance(parsed, dict):
            parsed = {"raw": parsed}
    except json.JSONDecodeError:
        parsed = {"summary": raw_text}
    return parsed, raw_text, duration_ms
