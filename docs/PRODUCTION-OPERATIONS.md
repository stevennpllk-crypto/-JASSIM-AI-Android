# JASSIM production deployment and operations

This is the ready-to-configure deployment for a Linux host that you control. It does not provision a VPS, GPU, domain, DNS record, billing account, or public endpoint. The runtime requires a host with Docker Compose v2, persistent disk, and enough memory for the selected Ollama model.

## 1. Host and DNS prerequisites

- A Linux server that remains powered on.
- Docker Engine and Docker Compose v2.
- A domain name whose A/AAAA records point to the server.
- Inbound TCP ports 80 and 443 allowed for Caddy certificate issuance and HTTPS; UDP 443 is optional for HTTP/3.
- Enough free disk for PostgreSQL, user data, and Ollama model weights.
- For GPU inference, an NVIDIA GPU plus a working NVIDIA Container Toolkit. The default CPU profile is intentionally small and is not a high-quality production model.

Do not expose PostgreSQL (5432), Ollama (11434), the API container port (8787), ADB (5037), or Binder devices to the public internet.

## 2. Create private secrets

On the host, clone the repository and create the private environment file:

```bash
cp .env.production.example .env.production
python3 -c 'import secrets; print(secrets.token_urlsafe(48))'
```

Generate separate values for `JASSIM_API_TOKEN` and `POSTGRES_PASSWORD`. Use a URL-safe random value for the database password because it appears in the internal PostgreSQL connection URL. Keep `.env.production` outside Git and restrict its file permissions:

```bash
chmod 600 .env.production
```

Set `JASSIM_DOMAIN` to the DNS hostname, not a URL. Set `JASSIM_CORS_ORIGIN` to the exact origin of the trusted dashboard (currently the repository's GitHub Pages origin). It must contain only the scheme and host, without a path or trailing slash.

## 3. Start the private stack with HTTPS

Start PostgreSQL, private Ollama, the API, and Caddy:

```bash
docker compose --env-file .env.production \
  -f docker-compose.yml \
  -f docker-compose.astra.yml \
  -f docker-compose.edge.yml \
  up -d --build
```

Caddy obtains and renews TLS certificates after the DNS record resolves and ports 80/443 are reachable. The API remains on the Docker network and its optional host binding is loopback-only. PostgreSQL has no published host port. Model initialization must finish before the API readiness check succeeds, so the first boot can take longer than a normal restart.

Verify the stack:

```bash
docker compose --env-file .env.production \
  -f docker-compose.yml -f docker-compose.astra.yml -f docker-compose.edge.yml ps

curl -fsS "https://$JASSIM_DOMAIN/health"
curl -fsS "https://$JASSIM_DOMAIN/ready"
```

`/health` is liveness/diagnostics; `/ready` is the model-readiness gate. A successful `/ready` response does not replace a real authenticated chat request.

## 4. Create the owner account before starting workers

Register an account through the HTTPS API. Use an email address and a strong, unique password:

```bash
curl -fsS -X POST "https://$JASSIM_DOMAIN/api/auth/register" \
  -H 'Content-Type: application/json' \
  -d '{"email":"OWNER_EMAIL","password":"REPLACE_WITH_A_STRONG_PASSWORD"}'
```

The response includes a user Bearer session token. Treat it like a password. Paste it into `ASTRA_WORKER_TOKEN` in `.env.production` on the server; never paste it into GitHub files, screenshots, or an APK. The account token is used by the optional worker processes and is distinct from `JASSIM_API_TOKEN`, which is the server-side operator credential.

The API has account-session authentication and the deployment uses PostgreSQL for account data, conversations, knowledge, and Astra tasks. Keep database/network backups protected because they contain user information.

## 5. Enable the four logical Astra workers

The four workers are separate service processes: planner, engineer, reviewer, and researcher. They are opt-in and do not start during the initial deployment. They share the private Ollama inference queue; the default concurrency is one model generation, so four worker containers do not mean four parallel GPU generations.

After a JASSIM account has been registered and `ASTRA_WORKER_TOKEN` has been set in the private environment file, start the workers:

```bash
docker compose --profile workers --env-file .env.production \
  -f docker-compose.yml -f docker-compose.astra.yml -f docker-compose.edge.yml \
  up -d astra-planner astra-engineer astra-reviewer astra-researcher
```

Check logs:

```bash
docker compose --profile workers --env-file .env.production \
  -f docker-compose.yml -f docker-compose.astra.yml -f docker-compose.edge.yml \
  logs --tail=100 astra-planner astra-engineer astra-reviewer astra-researcher
```

Check `GET /api/astra/status` and `GET /api/astra/agents` with the same account Bearer token. A role is online only after its process registers and reports a recent heartbeat. The workers produce proposals/reports only; they do not execute generated shell commands or code.

## 6. Connect the dashboard and Android app

After the server is verified, update `dashboard/connection.json` with the public HTTPS endpoint and mark the registry `configured`. The endpoint URL is public information; never put tokens in this file. Commit the connection metadata and allow the GitHub Pages workflow to publish it. The Android app rejects plain HTTP endpoints.

For web clients, keep `JASSIM_CORS_ORIGIN` limited to the exact trusted page origin. Native Android calls do not require browser CORS. Never add `*` as a production origin.

## 7. Backups and restore

Create a PostgreSQL backup:

```bash
bash scripts/backup-postgres.sh
```

The script saves a custom-format dump under the ignored `backups/` directory and writes a SHA-256 sidecar. Copy backups to storage outside the server; a backup on the same disk is not disaster recovery. Back up `.env.production` separately in an encrypted password manager or protected secret store.

Restore is destructive. First create a fresh backup, stop worker activity, and verify the target environment. Then run:

```bash
CONFIRM_RESTORE=YES bash scripts/restore-postgres.sh backups/FILE.dump
```

The restore script refuses to run unless the explicit confirmation variable is set. Perform periodic restore drills on a separate test database before relying on the backup process.

Ollama model weights live in the Docker volume `ollama-models`; back them up separately only if re-downloading the selected model is not acceptable. Caddy certificates and private keys live in `caddy-data`; preserve that volume for seamless certificate continuity.

## 8. GPU profile and capacity limits

On a properly configured NVIDIA host, add `-f docker-compose.gpu.yml` to the Compose commands. Do not enable higher `JASSIM_MAX_CONCURRENT` values until load tests show enough RAM/VRAM. Four workers share the same bounded queue. Increase model size, context, and concurrency one dimension at a time and measure Arabic/Tunisian quality, latency, memory use, and failure rates.

## 9. Android device control is a separate host capability

Astra Core is a task scheduler and private-model worker system; it does not create an Android emulator, virtual machine, KVM, Binder, or physical device. Actual Android operations require the separate `jassim-cloud-android` adapter and a Linux host with a real connected Android device or a correctly configured Android virtualization stack. A device is considered connected only when ADB reports state `device`. Never expose ADB or the device-control API directly to the public internet.

## 10. Operational definition of ready

Treat the platform as operational only after all of these checks are complete:

- DNS resolves to the chosen server and HTTPS works with a valid certificate.
- `/ready` reports the private model ready.
- A real authenticated chat request succeeds.
- PostgreSQL is reported as the active storage backend.
- An account can register/login and read its own data.
- Astra tasks can be created, claimed, completed, and retrieved.
- Worker status reflects actual heartbeats rather than the logical role definitions.
- A database backup is created and a restore has been tested.
- The Android adapter, if enabled, sees a real ADB device and completes an actual smoke test.

Until a host, domain, secrets, model, and device have been configured and verified, the code and Compose manifests are deployment-ready templates—not a live supercomputer or deployed cloud service.
