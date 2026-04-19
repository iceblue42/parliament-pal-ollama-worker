"""RunPod serverless handler that proxies to local Ollama native API.

Starts ``ollama serve`` on worker boot, waits for readiness, then forwards
incoming RunPod jobs to Ollama's native API (e.g. ``/api/chat``,
``/api/generate``).  Unlike the stock OpenAI-compat workers this preserves
critical Ollama options:

- ``think: false``   — stops Gemma 4 routing output into ``reasoning``
- ``format: {...}``  — JSON Schema grounding for structured output
- ``options.num_ctx`` — per-request context window (prevents silent 4 K
                        truncation of long parliamentary transcripts)

Client request shape (the ``input`` field of a RunPod job):

    {
      "path":    "/api/chat",                # default "/api/chat"
      "body":    { ... Ollama request ... }, # forwarded verbatim
      "timeout": 600                          # optional, seconds
    }

Response shape: the raw Ollama JSON body is returned as the job output.
On handler-level failures the output is ``{"error": "...", "status": <int>}``
so the client can distinguish transport errors from model errors.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time

import httpx
import runpod

OLLAMA_HOST = "http://127.0.0.1:11434"
READINESS_TIMEOUT_SECS = 180
DEFAULT_REQUEST_TIMEOUT_SECS = 600


def _start_ollama() -> None:
    env = os.environ.copy()
    env.setdefault("OLLAMA_MODELS", "/runpod-volume/ollama-models")
    env.setdefault("OLLAMA_HOST", "127.0.0.1:11434")
    print(
        f"[handler] starting ollama serve (OLLAMA_MODELS={env['OLLAMA_MODELS']})",
        flush=True,
    )
    subprocess.Popen(
        ["ollama", "serve"],
        env=env,
        stdout=sys.stdout,
        stderr=sys.stderr,
    )


def _wait_for_ollama() -> None:
    deadline = time.monotonic() + READINESS_TIMEOUT_SECS
    last_err: Exception | None = None
    while time.monotonic() < deadline:
        try:
            resp = httpx.get(f"{OLLAMA_HOST}/api/version", timeout=2.0)
            if resp.status_code == 200:
                print(f"[handler] ollama ready: {resp.json()}", flush=True)
                return
        except Exception as exc:
            last_err = exc
        time.sleep(1)
    raise RuntimeError(
        f"Ollama failed to become ready in {READINESS_TIMEOUT_SECS}s: {last_err}"
    )


def handler(job: dict) -> dict:
    job_input = job.get("input") or {}
    path = job_input.get("path") or "/api/chat"
    body = job_input.get("body") or {}
    timeout = float(job_input.get("timeout", DEFAULT_REQUEST_TIMEOUT_SECS))

    if not path.startswith("/"):
        path = f"/{path}"

    url = f"{OLLAMA_HOST}{path}"
    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.post(url, json=body)
    except httpx.HTTPError as exc:
        return {"error": f"ollama request failed: {exc}", "status": 599}

    if resp.status_code != 200:
        return {
            "error": f"ollama returned {resp.status_code}",
            "status": resp.status_code,
            "body": resp.text[:2000],
        }

    try:
        return resp.json()
    except ValueError:
        return {
            "error": "ollama returned non-JSON response",
            "status": resp.status_code,
            "body": resp.text[:2000],
        }


if __name__ == "__main__":
    _start_ollama()
    _wait_for_ollama()
    runpod.serverless.start({"handler": handler})
