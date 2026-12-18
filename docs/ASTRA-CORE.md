# Astra Core v1 — Task Orchestration

Astra Core is the first orchestration layer for the JASSIM cloud-computing workspace. It adds a durable, user-scoped work queue and a contract that real worker processes can use. It does **not** claim to have four running AI agents, a GPU cluster, or a permanently provisioned cloud host.

## What exists in v1

- Four logical worker roles: planner, engineer, reviewer, researcher.
- Persistent tasks, results, and lifecycle events in the configured shared database.
- PostgreSQL task claiming with `SELECT ... FOR UPDATE SKIP LOCKED`, so competing workers do not claim the same queued row.
- SQLite compatibility for local development; writes use an immediate transaction to serialize local claims.
- Expiring worker leases, hashed lease-token storage, heartbeat renewal, stale-lease rejection, retry limits, and cancellation.
- User scoping: workers can only claim and modify tasks belonging to the authenticated account.
- Bounded request/result sizes and no arbitrary shell/code execution in the API.

## API

All routes require the same authenticated Bearer session used by the JASSIM API.

| Method | Route | Purpose |
|---|---|---|
| GET | `/api/astra/status` | Queue counts and storage backend |
| GET | `/api/astra/agents` | Four role definitions and registered worker heartbeats |
| GET | `/api/astra/tasks` | List the current user's tasks |
| GET | `/api/astra/tasks/{task_id}` | Task details and event history |
| POST | `/api/astra/tasks` | Create a queued task |
| POST | `/api/astra/claim` | Claim the next task matching a worker role |
| POST | `/api/astra/infer` | Run a bounded generation through the shared private Ollama queue |
| POST | `/api/astra/heartbeat` | Renew a task lease |
| POST | `/api/astra/complete` | Submit a result and complete a task |
| POST | `/api/astra/fail` | Fail a task; retry while attempts remain |
| DELETE | `/api/astra/tasks/{task_id}` | Cancel a queued or running task |
| POST | `/api/plan` | Produce a validated, policy-gated task plan through private Ollama |

A worker claim response contains a one-time lease token. The database stores only its SHA-256 digest. The worker must present the token for heartbeat, completion, or failure. Expired leases cannot be renewed or completed by the former worker.

Example task creation:

```http
POST /api/astra/tasks
Authorization: Bearer <user-session>
Content-Type: application/json

{
  "title": "Review the Android build",
  "description": "Inspect build diagnostics and report verified failures.",
  "role": "reviewer",
  "priority": 7,
  "payload": {"project": "JASSIM AI"}
}
```

Worker role values are `planner`, `engineer`, `reviewer`, and `researcher`. A task may use `any` to be eligible for any of those roles.

## Central task planning

The authenticated `POST /api/plan` endpoint uses the configured private Ollama model to produce a bounded JSON plan. Each step includes an assigned logical agent, a read-only connector suggestion or `none`, a risk level, an approval policy, and acceptance criteria. The server validates the model output before returning it.

The Android Astra panel previews the plan and queues only steps marked `automatic`. Steps requiring confirmation or marked blocked remain out of the queue. Plans requiring missing user input are not queued. High-risk and critical steps cannot remain automatic after policy validation.

Queueing a plan step creates a task proposal for the relevant Astra worker. It does not execute shell commands, modify source files, deploy services, or run a Unity build. A separate, permissioned executor and review gate are required for those operations. A successful API response with `execution_state=planned` means planning succeeded, not that the task was executed.

## Database and deployment

The module uses the existing `backend/storage.py` connection factory. When `DATABASE_URL` is set and psycopg is installed, Astra tables are created in PostgreSQL. Otherwise it uses the existing SQLite data directory. Production multi-worker scheduling should use PostgreSQL; SQLite is a local fallback, not a distributed coordination database.

No database instance, GPU, cloud VM, public endpoint, or paid resource is provisioned by this change. Existing Docker and Colab paths remain subject to their current lifecycle and hardware limits.

## Four-agent boundary

The four roles are currently scheduling identities, not four active model instances. No worker is shown as online until it registers by making a claim request. Model execution remains governed by the existing Ollama readiness and concurrency settings. The safe default is not to run four simultaneous generations on a small GPU.

## Verification

`backend/test_astra_core.py` covers the SQLite lifecycle: role definitions, create/claim/heartbeat/complete, lease-token enforcement, expired lease rejection, user isolation, retries, cancellation, and status counts. PostgreSQL's `SKIP LOCKED` path requires an actual PostgreSQL integration test before it can be considered verified on a live database.


## Worker runtime

The file backend/astra_worker.py is the first worker process. It uses the task lease API, renews its lease while working, and submits a result or a retryable failure. Its four roles are started as separate containers by the optional docker-compose.astra.yml overlay.

All workers call the authenticated POST /api/astra/infer endpoint on the JASSIM API. That endpoint uses the existing private Ollama generation path and its shared semaphore/queue; workers do not connect to Ollama directly, so they cannot bypass the server's configured concurrency limit. The default remains one simultaneous model generation. Four containers therefore mean four independent role workers, not four simultaneous GPU generations.

The worker does not execute model-generated shell commands, run generated source code, download arbitrary files, or call tools. The current v1 result is a model-produced proposal/report only. Actual code changes still require a separately permissioned executor and review workflow.

## Optional PostgreSQL + worker deployment

The full production stack is documented in [PRODUCTION-OPERATIONS.md](PRODUCTION-OPERATIONS.md). It combines the base API/Ollama services, PostgreSQL, Caddy-managed HTTPS, and four worker containers under the opt-in `workers` Compose profile.

Start the API and database first. Register a JASSIM account over HTTPS, save that account's session token as `ASTRA_WORKER_TOKEN` in the private `.env.production` file, then explicitly start the worker profile. The worker containers are not started by the default Compose command. This avoids starting workers with missing credentials.

The PostgreSQL data volume persists tasks and lifecycle events. The deployment guide includes tested Compose validation, backup and restore scripts, secret requirements, DNS/TLS setup, and readiness checks. Never commit `.env.production`, worker session tokens, database dumps, or private keys.

The model inference queue remains bounded. Four worker containers do not imply four concurrent model generations; raise `JASSIM_MAX_CONCURRENT` only after measuring the actual host's RAM/VRAM, throughput, and failure rates.

## Device-control integration boundary

jassim-cloud-android remains the separate Android device-control adapter. Its PostgreSQL session-persistence implementation is under review in its own pull request (#6); it has passed its PostgreSQL integration CI, but it is not merged or deployed yet. It still needs a Linux host with working KVM/Binder or a connected Android device for real device control. Astra v1 does not yet invoke the Android adapter, create virtual machines, or stream device screens. Linking a worker to a real execution environment is a later, explicitly permissioned integration.


## Mobile dashboard

The Arabic dashboard now includes a Centre Astra view. It uses the account session already held by the JASSIM dashboard to show queue counts, registered worker roles, task history, task results, task creation, and cancellation. The view reads only the signed-in user's Astra records. It does not show workers as online until their process has polled the API and registered a recent heartbeat.
