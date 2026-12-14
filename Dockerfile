FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    JASSIM_HOST=0.0.0.0 \
    JASSIM_PORT=8787 \
    JASSIM_DATA_DIR=/data \
    JASSIM_OLLAMA_MODEL=qwen2.5:0.5b \
    JASSIM_NUM_CTX=2048 \
    JASSIM_NUM_PREDICT=512 \
    JASSIM_HISTORY_CHAR_BUDGET=8000 \
    JASSIM_REQUEST_TIMEOUT=300 \
    OLLAMA_NUM_PARALLEL=1 \
    OLLAMA_MAX_LOADED_MODELS=1

WORKDIR /app

# Keep expensive runtime installation independent of backend source changes.
# This allows BuildKit to reuse the Ollama/Python dependency layer on code-only commits.
RUN apt-get update \
    && apt-get install -y --no-install-recommends bash ca-certificates curl zstd \
    && curl -fsSL https://ollama.com/install.sh | sh \
    && pip install --no-cache-dir 'psycopg[binary]>=3.2,<4' \
    && useradd --system --uid 10001 --create-home jassim \
    && useradd --system --uid 10002 --create-home ollama \
    && mkdir -p /data \
    && apt-get purge -y --auto-remove curl \
    && rm -rf /var/lib/apt/lists/*

COPY backend/ /app/
RUN chown -R jassim:jassim /app /data

USER root
EXPOSE 8787

HEALTHCHECK --interval=30s --timeout=5s --start-period=180s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8787/health', timeout=3)"

CMD ["python", "/app/entrypoint.py"]
