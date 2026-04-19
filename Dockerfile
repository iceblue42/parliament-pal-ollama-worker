# Serverless Ollama worker for Parliament Pal.
# Wraps the official ollama image with a RunPod serverless handler that
# proxies incoming jobs to Ollama's NATIVE /api/chat endpoint so we can
# pass think:false, format:<schema>, and per-request num_ctx — features
# the off-the-shelf OpenAI-compat workers silently drop.

FROM ollama/ollama:0.21.0

RUN apt-get update && \
    apt-get install -y --no-install-recommends python3 python3-pip ca-certificates && \
    rm -rf /var/lib/apt/lists/*

RUN python3 -m pip install --break-system-packages --no-cache-dir \
      runpod==1.7.7 \
      httpx==0.27.2

COPY handler.py /handler.py

ENV OLLAMA_MODELS=/runpod-volume/ollama-models
ENV OLLAMA_HOST=127.0.0.1:11434
ENV OLLAMA_KEEP_ALIVE=5m

ENTRYPOINT []
CMD ["python3", "-u", "/handler.py"]
