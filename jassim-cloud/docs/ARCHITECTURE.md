# JASSIM Cloud — Architecture decisions (bootstrap)

## Non-negotiable design constraints

1. Keep the existing JASSIM AI application and this cloud foundation isolated.
2. Preserve the private Ollama/Qwen primary-runtime policy. No implicit provider fallback.
3. Keep control-plane/API services separate from model inference workers.
4. Never treat disk storage as compute or GPU capacity.
5. Do not claim 24/7 availability until redundancy, monitoring, failover, and recovery tests pass.
6. No paid resource, billing change, or production deployment without explicit approval.

## Intended layers

- **Edge/API gateway:** TLS termination, authentication, rate limiting, request-size limits.
- **Control plane:** service discovery, health, worker registration, job lifecycle.
- **Inference plane:** Ollama initially; model weights preloaded on independently provisioned workers.
- **Data plane:** persistent metadata/database and object storage with tested backups.
- **Reliability plane:** metrics, alerts, restart policy, health-based routing, failover drills.

## Failure model

A single host is a single point of failure. Two API replicas do not make model inference highly available if both depend on one GPU worker. A true failover design requires a second independently reachable inference capacity or an explicitly accepted degraded mode. State must be externalized before replicas can be safely replaced.

## Bootstrap implementation

This first commit implements only a small liveness/readiness service. It uses Python's standard library to avoid external runtime dependencies. It does not expose prompts, model access, or administration to the public internet.

## Next engineering gates

1. Add automated unit/integration tests for health and readiness.
2. Define a versioned worker protocol and authenticated registration.
3. Add configuration validation and structured observability.
4. Add durable job state and idempotency.
5. Add gateway authentication and abuse controls before any public endpoint.
6. Evaluate free compute options separately; never assume free GPU availability or uninterrupted sessions.
