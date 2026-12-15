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
| POST | `/api/astra/heartbeat` | Renew a task lease |
| POST | `/api/astra/complete` | Submit a result and complete a task |
| POST | `/api/astra/fail` | Fail a task; retry while attempts remain |
| DELETE | `/api/astra/tasks/{task_id}` | Cancel a queued or running task |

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

## Database and deployment

The module uses the existing `backend/storage.py` connection factory. When `DATABASE_URL` is set and psycopg is installed, Astra tables are created in PostgreSQL. Otherwise it uses the existing SQLite data directory. Production multi-worker scheduling should use PostgreSQL; SQLite is a local fallback, not a distributed coordination database.

No database instance, GPU, cloud VM, public endpoint, or paid resource is provisioned by this change. Existing Docker and Colab paths remain subject to their current lifecycle and hardware limits.

## Four-agent boundary

The four roles are currently scheduling identities, not four active model instances. No worker is shown as online until it registers by making a claim request. Model execution remains governed by the existing Ollama readiness and concurrency settings. The safe default is not to run four simultaneous generations on a small GPU.

## Verification

`backend/test_astra_core.py` covers the SQLite lifecycle: role definitions, create/claim/heartbeat/complete, lease-token enforcement, expired lease rejection, user isolation, retries, cancellation, and status counts. PostgreSQL's `SKIP LOCKED` path requires an actual PostgreSQL integration test before it can be considered verified on a live database.
