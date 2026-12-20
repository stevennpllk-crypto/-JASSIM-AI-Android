# JASSIM Cloud Worker Protocol — Design v0

This document defines the next implementation boundary. It is a design contract, not an implemented or deployed API.

## Security model
- All worker traffic must use HTTPS. Plain HTTP is permitted only on loopback during local development.
- Workers are provisioned by an operator. There is no open self-registration endpoint.
- Each worker receives its own random credential. A credential is never shared across workers and is stored hashed or encrypted at rest by the control plane.
- Requests are authenticated with an HMAC-SHA256 signature over the HTTP method, canonical path, timestamp, nonce, and SHA-256 body digest.
- The server rejects stale timestamps, invalid signatures, unknown workers, and reused nonces. Nonces are retained for at least the accepted timestamp window.
- Credentials can be revoked independently and must support rotation. Secrets must never appear in logs, status responses, job payloads, or source control.
- Workers pull work from the control plane. The control plane does not open inbound connections to worker machines.
- The Ollama listener remains private to the worker host/network. It is not exposed as a public worker API.

## Worker identity and capabilities
A worker record contains:
- immutable worker_id;
- credential version and revocation state;
- status: offline, ready, busy, or draining;
- heartbeat timestamp and lease expiry;
- advertised capabilities: model names, supported task types, memory class, and runtime version;
- last health result and a bounded diagnostic code.

A worker may advertise only capabilities verified locally. The control plane must not treat a model name in an advertisement as proof that inference succeeds.

## Proposed versioned routes
All routes below are authenticated except /health, which is process liveness only.
- POST /v1/workers/heartbeat: renew the worker lease and report status/capabilities.
- POST /v1/workers/poll: request one compatible job; return 204 when no job is available.
- POST /v1/jobs/{job_id}/claim: atomically claim a leased job using a server-issued lease token.
- POST /v1/jobs/{job_id}/events: append progress or terminal result events.
- POST /v1/jobs/{job_id}/renew: renew a running job lease.

The exact JSON schemas and status codes must be frozen in OpenAPI before implementation.

## Job lifecycle
queued -> leased -> running -> succeeded | failed | cancelled
- A job is assigned with a short lease and a unique attempt identifier.
- A worker must claim the lease before starting inference.
- Heartbeats renew active leases. Expired leases return to queued only within a configured retry budget.
- Every state transition is conditional on the current state and attempt identifier.
- Result submission is idempotent. Repeated submissions for the same attempt return the original accepted result.
- A job is never silently reassigned while its lease is valid.
- Cancellation is cooperative; a worker acknowledges cancellation and stops accepting new work.

## Scheduling constraints
- Match jobs only to workers advertising the required model and task capability.
- Enforce per-worker concurrency and queue limits.
- Prefer workers with a healthy runtime and an unexpired lease.
- Do not schedule to a worker whose Ollama runtime is unreachable.
- Do not claim high availability from multiple API replicas when only one inference worker exists.

## Privacy and retention
- Store prompts and outputs only in the configured JASSIM data store, with explicit retention controls.
- Keep operational logs metadata-only by default; never log authorization headers, signatures, credentials, or full prompts.
- Apply request-size limits and bounded response sizes.
- Define deletion and backup-restoration behavior before enabling persistent user conversations.

## Acceptance tests required before enabling worker routes
1. Invalid, revoked, stale, and replayed signatures are rejected.
2. A worker cannot read another worker's private diagnostics or credentials.
3. Concurrent polls cannot lease the same job twice.
4. Expired leases are recovered exactly once within the retry budget.
5. Duplicate result submissions are idempotent.
6. A worker with an unhealthy Ollama runtime receives no inference jobs.
7. No public route can reach the worker's Ollama administrative or model-management interface.

No worker routes, credential issuance, scheduler, or job database are implemented by this document.
