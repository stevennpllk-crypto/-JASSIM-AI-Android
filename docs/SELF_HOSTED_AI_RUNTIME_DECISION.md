# JASSIM AI — Self-hosted runtime decision

Status: approved architecture direction; deployment is still blocked on verified compute capacity.

## Product requirement
JASSIM must not depend on OpenAI, another hosted AI API, or a third-party model provider. The only inference engine is a model operated by the JASSIM project (Ollama or a compatible self-hosted runtime). The Android app and public dashboard call the JASSIM backend only.

## Important distinction
"No external AI provider" is achievable. "Unlimited use at zero operating cost" is not: every generated token consumes CPU/GPU, memory, storage, bandwidth, and electricity. Public launch therefore requires a compute budget, fair-use limits, abuse protection, and capacity monitoring. Do not promise unlimited usage.

## Target architecture
1. Public clients: Android app and responsive web dashboard.
2. JASSIM API: HTTPS only; authentication, per-account quotas, request validation, rate limiting, queueing, and usage accounting.
3. Private inference worker: Ollama serving the selected open-weight model; no provider fallback and no client-supplied provider/API key.
4. Data layer: persistent account/chat storage, encrypted secrets, backups, retention controls.
5. Operations: health/readiness endpoints, model-loaded check, queue depth, latency, resource use, error rate, and alerts.

## Offline behavior
The app may offer an optional small on-device model in a later release, but it is not the default and must not silently replace the private JASSIM model. Offline capability depends on the user's hardware and requires downloading model files. Low-memory Android devices must not be forced to load large models.

## Release gates
- Keep dashboard/connection.json marked unavailable until a real HTTPS endpoint has passed /health and /ready.
- Verify the runtime identifies itself as the private JASSIM/Ollama engine.
- Run a real authenticated prompt and verify a non-empty model response.
- Test concurrent requests, rate limits, abuse controls, persistence, backup/restore, and cold starts.
- Never commit credentials, tokens, or private endpoints to source control.
- Publish a signed release APK and a privacy policy only after the above gates pass.

## Cost and hosting policy
Free hosting may be used for development and limited demonstrations only when its current limits are verified. Do not claim reliable public service, persistent availability, or unlimited usage on a free sleeping instance. Do not enable paid resources or incur charges without explicit owner approval.

## Current state
The UI and Android build have passed CI smoke tests. The private inference service is not provisioned at a verified public HTTPS endpoint. Consequently, this repository is not yet ready for a production public launch.
