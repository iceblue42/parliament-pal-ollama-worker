# parliament-pal-ollama-worker

RunPod serverless worker that wraps Ollama's native API for the Parliament Pal
backend. Exists because the off-the-shelf OpenAI-compat Ollama workers silently
drop the three Ollama-native options the backend depends on:

- `think: false` — required to stop Gemma 4 emitting empty `content` with the
  real output stashed in `reasoning`
- `format: { ...JSON Schema }` — schema grounding for `summary_generator`,
  `profile_generator`, etc.
- `options.num_ctx` — per-request context window (long sitting transcripts
  exceed Ollama's 4 K default and would otherwise be silently truncated)

## How it works

On worker boot:

1. `ollama serve` is spawned as a background process. Models are read from
   `/runpod-volume/ollama-models` (the network volume).
2. The handler polls `/api/version` until Ollama is ready.
3. `runpod.serverless.start` accepts jobs and forwards them to local Ollama.

## Job input

```json
{
  "input": {
    "path": "/api/chat",
    "body": {
      "model": "gemma4:31b",
      "messages": [{"role": "user", "content": "Hello"}],
      "stream": false,
      "think": false,
      "options": {"num_predict": 64, "num_ctx": 8192, "temperature": 0.3}
    },
    "timeout": 600
  }
}
```

`path` defaults to `/api/chat`. Any Ollama endpoint works
(`/api/generate`, `/api/tags`, `/api/show`, etc.).

## Job output

The raw Ollama JSON body, returned as-is. On handler-level failure:

```json
{"error": "<message>", "status": <int>, "body": "<first-2k-chars>"}
```

## Deployment

Serverless endpoint on RunPod, built from this repo (Dockerfile at root).
Environment variables required on the endpoint:

- `OLLAMA_MODELS` — `/runpod-volume/ollama-models` (default in Dockerfile)
- Network volume attached to `/runpod-volume` containing the pre-downloaded
  Ollama model blobs (e.g. `gemma4:31b` already pulled once on a pod)

GPU: 24 GB class (RTX 4090 / A5000 / L4 / 3090) for Gemma 4 31B Q4.
