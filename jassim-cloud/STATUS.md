# Bootstrap status

- [x] Isolated project directory created.
- [x] Standard-library HTTP service implemented.
- [x] Liveness and dependency readiness separated.
- [x] Ollama-only dependency probe; no external AI fallback.
- [x] Non-root Docker image definition.
- [x] Process-level smoke test implemented with Python's standard-library unittest.
- [x] Local smoke test passed: `python -m unittest discover -s tests -v`.
- [x] Dedicated path-filtered GitHub Actions workflow added, including feature-branch push and manual triggers.
- [x] Authenticated pull-based worker protocol documented.
- [ ] Confirm GitHub Actions result on this branch after latest commits.
- [ ] Replace the bootstrap HTTP server with a production-grade server before public exposure.
- [x] Implement local worker credential provisioning, authentication, capability-aware job leasing, job lifecycle, and expired-lease recovery in the transport-agnostic control-plane module.
- [x] Add four standard-library control-plane tests covering authentication, capability filtering, lease lifecycle, replay rejection, and recovery.
- [ ] Add durable state, observability, and recovery.
- [ ] Deploy only after explicit user approval and a verified free compute host.

No live server has been provisioned or started. The local smoke test verifies only process liveness and the expected not-ready response when Ollama is not configured; it does not test model inference, container startup, or production security. The worker protocol document is a design contract, not an implemented network API. The new control-plane module is implemented locally in-process only; it exposes no HTTP worker routes and is not safe to expose directly to the internet.
