# JASSIM Cloud Core — Bootstrap

This directory is the first isolated foundation for a self-hostable JASSIM AI control/API service. It does **not** change the existing Android app, the current production service, or the Ollama-only inference policy.

## Scope of this first step

- A minimal Python standard-library HTTP service.
- Explicit liveness (`/health`) and dependency readiness (`/ready`) endpoints.
- Ollama connectivity discovery without silently switching to a hosted AI provider.
- Container build running as a non-root user.
- No API keys, paid resources, deployment, or production configuration changes.

## Run locally

```bash
cd jassim-cloud
python3 -m jassim_cloud
```

By default the service binds to `127.0.0.1:8787`. To test the Ollama dependency, set `JASSIM_OLLAMA_URL=http://127.0.0.1:11434`. The service reports ready only when Ollama responds to `/api/tags`.

For a container build:

```bash
docker build -t jassim-cloud-core -f Dockerfile .
docker run --rm -p 8787:8787 -e JASSIM_HOST=0.0.0.0 jassim-cloud-core
```

The container alone does not include model weights or Ollama. Connect it to an independently managed Ollama runtime when one is available.

## Endpoints

- `GET /health`: process liveness; does not claim the model is ready.
- `GET /ready`: dependency readiness; returns HTTP 503 if Ollama is unset or unreachable.
- `GET /v1/status`: safe diagnostic summary, never returns environment variable values or secrets.

## Safety boundaries

This bootstrap intentionally exposes no chat/inference endpoint and no unauthenticated administrative actions. Do not expose it to the public internet until authentication, TLS, rate limits, request limits, audit logging, and secret management have been implemented and tested.

## Status

Bootstrap only. No high-availability guarantee, no persistent database, no GPU provisioning, and no 24/7 hosting is included in this step.
