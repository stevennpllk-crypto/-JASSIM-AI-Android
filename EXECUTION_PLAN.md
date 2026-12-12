# JASSIM AI — Execution Plan

Updated: 2026-12-09
Target branch: feature/supercomputer-chat-interface

This document is the implementation order and release gate for JASSIM AI. A phase is not complete because code was committed or CI is green; it is complete only when its exit criteria are met with recorded evidence.

## Product objective

Deliver an Arabic-first Android and web assistant with a ChatGPT-like conversation interface, private model inference, reliable sessions and history, useful attachments/tools, and transparent service health. Preserve the self-hostable architecture and keep all deployment choices within an explicitly approved zero-cost budget.

## Architecture decision

- **Web dashboard:** GitHub Pages for the static dashboard. It is suitable for HTML/CSS/JavaScript, not Python API hosting or model inference.
- **API and data:** keep the Python API and SQLite/PostgreSQL storage as a separate service. The API must use persistent storage and HTTPS; never put operator secrets in the APK or browser.
- **Inference:** Ollama remains a private, separately managed service. Do not try to run Ollama inside GitHub Pages, Cloudflare Workers, or a low-memory static/serverless free tier.
- **Free development runtime:** Google Colab may be used for temporary testing and demonstrations only. Its runtime, GPU, and tunnel are ephemeral; the product must display offline/degraded state after the session ends.
- **Production endpoint:** do not switch dashboard/connection.json to a new provider until HTTPS, /health, /ready, authenticated inference, CORS, persistence, and Android connectivity have all been verified. Do not create paid resources, enable billing, or upgrade a plan.
- **Current endpoint:** retain the existing configured endpoint as-is until its actual status is checked. A configured URL is not proof that the model is ready.

## Ordered delivery phases

### Phase 1 — Reproducible baseline and release safety
- Inspect branch state, CI workflow, backend tests, Android build, dashboard, and current endpoint.
- Make emulator smoke tests distinguish app launch, signed-in chat, message submission, assistant response, and microphone capability.
- Prevent overlapping push/pull-request workflows from needlessly cancelling the only useful emulator run.
- Preserve build logs, screenshots, diagnostics, and APK artifacts.
- **Exit criteria:** backend tests pass; APK builds and installs; app reaches a documented state; failures are explicit and reproducible.

### Phase 2 — Connection, account, and first-run flow
- Make first launch clearly distinguish endpoint discovery, API liveness, model readiness, and account authentication.
- Remove misleading setup/login overlays when a valid session already exists; never bypass authentication for a real user.
- Provide safe registration/login/session-expiry and sign-out behavior.
- **Exit criteria:** clean install, returning user, invalid credentials, expired session, offline API, and model-not-ready cases are tested.

### Phase 3 — Core conversation experience
- Keep the full-page conversation with the bottom composer: attachment plus menu, text entry, voice input, and blue send action.
- Verify keyboard dismissal/resizing, RTL layout, long messages, streaming, stop, retry, and conversation restore.
- Add accessible labels and useful empty/loading/error states.
- **Exit criteria:** each visible control has a real action; Android UI tests verify a user message appears outside the composer and a real assistant response arrives from the configured private model.

### Phase 4 — Private hosting and zero-cost deployment path
- Publish the static dashboard on GitHub Pages.
- Keep API and Ollama separate; validate a temporary Colab profile only for experiments.
- Add one deployment guide for secrets, persistent storage, HTTPS tunnel/proxy, health/readiness checks, restart, backup, and rollback.
- Maintain a clear temporary/free-session status when the host sleeps or disconnects.
- **Exit criteria:** a verified HTTPS endpoint passes /health, /ready, authenticated inference, CORS, storage persistence, and Android connection tests. No paid service or billing activation.

### Phase 5 — Reliability, security, and observability
- Add request IDs, structured redacted logs, bounded retries, rate-limit tests, safe error codes, and latency/readiness monitoring.
- Test session isolation, conversation ownership, upload validation, file size limits, and secret redaction.
- Add database backup/restore and migration tests.
- **Exit criteria:** security tests and a restore drill pass; diagnostics contain no tokens or private message content.

### Phase 6 — Attachments, knowledge, and tools
- Add staged file upload and extraction (PDF, DOCX, TXT), per-user knowledge retrieval with citations, and conversation search/export.
- Add deterministic tools first (calculator, unit conversion, date/time), then web search and sandboxed code execution with explicit permission gates.
- Add image/audio workflows only after permission, privacy, and device-compatibility tests.
- **Exit criteria:** each tool has success/failure/permission tests and reports only verified results.

### Phase 7 — Model quality and release
- Benchmark Arabic, Tunisian Arabic, factuality, reasoning, coding, latency, and memory footprint on candidate models.
- Choose model profiles by host capability; do not promise a larger model on insufficient RAM/VRAM.
- Produce versioned APKs, release notes, checksums, and a rollback path.
- **Exit criteria:** benchmark results, device smoke test, security suite, and release artifact are all available.

## Working rules

1. No paid deployment, billing activation, subscription, or resource upgrade without explicit user approval.
2. Never claim a feature, hosting state, test, or deployment succeeded without evidence.
3. Do not expose secrets or change the production endpoint speculatively.
4. Prefer small commits with one purpose and run the narrowest relevant tests, then the full CI.
5. Do not merge a draft pull request or publish a release until its release gates pass.
6. Treat emulator screenshots and accessibility dumps as evidence; a green build alone does not prove the UI works.
7. Keep the app usable on entry-level Android devices and unstable mobile networks.

## Immediate next action

Complete Phase 1 by inspecting the latest CI run and artifacts, fixing the first reproducible failure, and obtaining a clean emulator run. Only then proceed to Phase 2.


## Parallel completion batch — 2026-12-11

Tracking issue: https://github.com/stevennpllk-crypto/-JASSIM-AI-Android/issues/60

Start independent workstreams together where their inputs are available:
1. UI interaction/accessibility audit and conversation lifecycle tests.
2. Account/session edge cases; Google OAuth remains gated on a valid Google Cloud Web Client ID and exact authorized origin.
3. Attachment contract and extraction (TXT/Markdown/CSV/JSON first, then bounded PDF/DOCX); Android voice and Web Speech transcription verification. Image understanding stays disabled until a private vision model and request contract are proven.
4. Reliability/security: diagnostic repair recommendations only, structured redacted logs, request IDs, retry/rate limits, account isolation, backup/restore tests.
5. Knowledge citations, conversation search/export, and permission-tested deterministic tools.
6. Arabic/Tunisian Arabic model-quality, latency, and memory benchmarks.
7. Self-hosted API/Ollama operations, persistent storage, HTTPS, health/readiness/inference/CORS, and release/rollback documentation.

The backend, dashboard static checks, and private runtime checks are independent candidates for parallel CI jobs. APK build and emulator smoke are a dependent lane; the emulator must not start until an APK exists. Production/OAuth integration is gated on external configuration. Record each lane as complete only with test or deployment evidence. Keep all work on the feature branch; no paid resources and no automatic merge.
