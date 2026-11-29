# JASSIM AI — Reliable / always-on deployment

This deployment runs the API and Ollama together on an always-on Linux host (VPS or your own server). It is not a way to keep a Colab session alive.

## What it improves

- Docker restarts the API and Ollama after a host/container restart or process crash (`restart: unless-stopped`).
- Model weights and SQLite conversations live in persistent named volumes.
- The selected model is pulled before the API starts.
- The API container checks `/ready`, so a live Python process is not mistaken for a working model.
- The API binds to host loopback only. Put a trusted HTTPS reverse proxy or a named Cloudflare Tunnel in front of it; do not expose port 8787 directly.

## Requirements

- An always-on Linux host with Docker Engine and Docker Compose.
- Enough RAM/VRAM for the selected model. The Railway low-memory profile uses `qwen2.5:0.5b` (small and CPU-only, but noticeably less capable). For better Arabic quality and reasoning, use `qwen3.5:4b` on a host with several GB of free RAM or a GPU; use `qwen3.5:9b` only on a suitably provisioned GPU host.
- CPU-only operation is supported but can be much slower. For NVIDIA GPU acceleration, install the NVIDIA Container Toolkit and use the GPU override.

## Connecting a remote Ollama host safely

If Ollama runs on a separate host (including a temporary Colab session), set `JASSIM_OLLAMA_URL` on the API service to that host's HTTPS endpoint. Do not use `127.0.0.1:11434` across separate containers: loopback points back to the API container. Ollama's HTTP API has no built-in authentication, so put a trusted HTTPS reverse proxy in front of it, require a bearer token at that proxy, and set the same secret as `JASSIM_OLLAMA_AUTH_TOKEN` on the API service. The backend sends the token for non-streaming chat, streaming chat, model listing, and readiness probes. The API rejects remote `http://` Ollama URLs at startup; plain HTTP is accepted only for loopback (`localhost`, `127.0.0.1`, or `::1`). Remote URLs must use HTTPS. Redirects are limited to the same scheme, host, and port, so HTTPS downgrade and cross-host redirects are blocked before credentials can be forwarded. Do not put credentials, query strings, or fragments in `JASSIM_OLLAMA_URL`. Never expose raw port 11434 or an unauthenticated tunnel. Use `/ready` to verify the model host; `/health` only proves the API process is alive.

## Model quality

The Colab notebook automatically selects a larger Qwen model when an NVIDIA GPU is detected. The Railway single-container profile is intentionally constrained to Qwen2.5 0.5B with a 2048-token context and one concurrent generation to fit the currently allocated 1 GB RAM / 1 vCPU. This is a compatibility baseline, not a ChatGPT-class model. For a public service intended for sustained use, provision a larger always-on host and upgrade to Qwen3.5 4B or better after measuring memory and latency. This constrained profile caps generated output at 512 tokens and runs one generation at a time. It is intended only to prove the private inference path on the current allocation; evaluate Arabic/Tunisian answer quality and latency before inviting public users.

## First start

1. Clone this repository on the server.
2. Copy `.env.example` to `.env`.
3. Generate a private token and place it in `.env`:

   ```sh
   python3 -c "import secrets; print(secrets.token_urlsafe(48))"
   ```

4. Set `JASSIM_CORS_ORIGIN` to the exact HTTPS dashboard origin, or leave it empty if you do not use the browser dashboard.
5. Start:

   ```sh
   docker compose --env-file .env -f docker-compose.yml up -d --build
   ```

   On an NVIDIA host:

   ```sh
   docker compose --env-file .env -f docker-compose.yml -f docker-compose.gpu.yml up -d --build
   ```

6. Check:

   ```sh
   docker compose --env-file .env -f docker-compose.yml ps
   docker compose --env-file .env -f docker-compose.yml logs -f ollama jassim-api
   ```

7. Configure Android with the public HTTPS URL and the private token from `.env`. Never commit the token or place it in the APK.

## Persistence and recovery

- SQLite is stored in `jassim-data`; model weights are stored in `ollama-models`.
- Back up the database volume before upgrades. Find the exact volume name with `docker volume ls`; Compose may prefix it with the project name.
- Docker starts services again after a host reboot. If model download or API startup failed, inspect logs and run `docker compose ... up -d` again.
- A health check reports an unhealthy service. Docker's restart policy restarts crashed processes, but does not automatically restart a process that remains alive while unhealthy. Monitor `/ready` externally and alert/restart on sustained failures; test backup restoration periodically.

## Honest limits

- This provides restartability only on a host that remains powered and connected. It cannot prevent a provider from suspending a free instance.
- A stable public address requires a domain/reverse proxy or a configured named tunnel. Cloudflare Quick Tunnel URLs are temporary.
- The shared Bearer token is still one shared identity, not individual accounts.
- `/health` is liveness/diagnostics. `/ready` returns HTTP 503 unless the API token is configured and Ollama is reachable with the configured model installed.


## OpenAI Responses provider (server-side secret)

To use OpenAI as the JASSIM inference engine, set `JASSIM_PROVIDER=openai`, `OPENAI_MODEL=gpt-6.2-sol` (or another model enabled for the API project), and `OPENAI_API_KEY` in the Railway service Variables. The API key is read only by the backend process; it must never be placed in Android assets, browser JavaScript, public JSON, logs, or committed files. Public users only authenticate to JASSIM and never enter a provider key. Keep JASSIM account/session authentication and request limits enabled. OpenAI API usage is billed separately from ChatGPT subscriptions. Do not enable the provider until an authorized account owner has configured an API key and spending limits. When `JASSIM_PROVIDER=openai`, the entrypoint does not start or download Ollama. There is no automatic fallback to Ollama if the OpenAI provider fails. `/ready` confirms that server configuration exists; a successful chat request is still required to prove upstream inference.
