# Self-host JASSIM AI

This repository already includes a three-service Docker Compose deployment:
- `ollama`: private inference engine, not exposed publicly.
- `ollama-model-init`: downloads the configured model once when needed.
- `jassim-api`: authenticated API and persistent chat/account data.

No OpenAI API, third-party hosted AI provider, or provider fallback is used. The host owner supplies the compute, storage, network, backups, and operating budget.

## Requirements

- Linux host with Docker Engine and Docker Compose v2.
- Persistent disk for model weights and account/chat data.
- RAM/CPU or compatible GPU sized for the selected model and real concurrent load.
- A domain and HTTPS reverse proxy for public access.

The default `qwen2.5:0.5b` is a small smoke-test model, not ChatGPT-equivalent. A larger model can improve response quality but requires substantially more memory and compute. Benchmark before choosing a public default. A free sleeping host is not an always-on public service.

## Configure

```bash
cp .env.example .env
```

Edit `.env` on the host:
- Set `JASSIM_API_TOKEN` to a unique random secret (generate with `python3 -c 'import secrets; print(secrets.token_urlsafe(48))'`).
- Set `JASSIM_CORS_ORIGIN` to the exact public dashboard origin, without a path.
- Choose `JASSIM_OLLAMA_MODEL` according to available hardware.
- Set `GOOGLE_OAUTH_CLIENT_ID` only after creating the matching Google OAuth web client and configuring its authorized origins.
- Keep `JASSIM_OLLAMA_URL` managed by Compose; Ollama stays on the private Docker network.

Never commit `.env`, tokens, OAuth secrets, database credentials, or model files.

## Start

```bash
docker compose up -d --build
docker compose logs -f ollama-model-init jassim-api
```

The first model download can take time. Check the local endpoints:

```curl -i http://127.0.0.1:8787/health
curl -i http://127.0.0.1:8787/ready
```

`/health` reports API liveness. `/ready` must return HTTP 200 and JSON with `"ready": true` and `"engine": "private-ollama"`. A live API with a missing model is not ready to serve chat.

## Public HTTPS

Compose binds the API to loopback. Put Caddy, Nginx, or another maintained TLS reverse proxy on the same host and proxy HTTPS traffic to `127.0.0.1:8787`. Do not publish port 11434 or expose Ollama directly. Keep long request/read timeouts suitable for model inference and preserve streaming if enabled.

Do not change `dashboard/connection.json` from `unavailable` to `configured` until the public HTTPS `/health` and `/ready` pass, and a real authenticated chat request returns a non-empty answer. The readiness response must identify `private-ollama`.

## Persistence and operations

Compose defines persistent named volumes:
- `ollama-models`: private model weights.
- `jassim-data`: database and JASSIM state.

Back up both, encrypt backups, and test restore. If deploying multiple API replicas, configure PostgreSQL with `DATABASE_URL`; do not share SQLite across replicas. Monitor disk, RAM/VRAM, CPU/GPU, queue depth, latency, error rate, and concurrent requests. Set conservative per-account quotas and rate limits before public traffic.

## Public launch checklist

- HTTPS, firewall, DNS, and host security updates.
- Strong API token, secret rotation, and protected environment file.
- Exact CORS origin and correctly configured OAuth (if enabled).
- Privacy policy, data retention, account deletion, abuse reporting, and backup/restore process.
- Load test at expected concurrency and verify the host does not run out of memory.
- Signed Android release and real-device tests for registration, login, chat, reconnect, and persistence.

This guide does not provision a server, domain, or public endpoint. Those require a host and DNS under the project owner's control. Do not promise unlimited use or permanent free availability: inference consumes compute and storage, and capacity is finite.
