# JASSIM AI SUPERCOMPUTER — Unified Integration Blueprint

Status: architecture baseline; implementation and end-to-end verification are still required.
Base: `release/supercomputer-mainline`
Working branch: `feature/unified-supercomputer-core`

## Product contract

JASSIM is one Arabic-first Android chat application backed by a modular task orchestrator. A user describes an outcome in natural language; the system classifies the task, creates a plan, invokes only the tools required, records progress, validates outputs, and presents artifacts and a preview in the same conversation.

The product must never claim it can build literally anything. It must report capability, resource, licensing, and verification limits before execution. "Done" means the output exists and passed its stated checks, not merely that a model generated code.

## Target architecture

1. **Android client** — conversation UI, streaming, file selection, voice input, task progress, artifact list, preview, and approval prompts. The phone is a controller, not the primary build machine.
2. **Conversation/API gateway** — account-scoped sessions, chat history, task state, permissions, request IDs, quotas, and streaming.
3. **Task orchestrator** — converts a user request into a typed plan with acceptance criteria and dependency graph. Each task is routed to a registered executor.
4. **Specialist capabilities** — research, coding, web/app generation, Android packaging, Unity/3D project preparation, image/media workflows, data analysis, and Android device testing. These are adapters around actual tools/services, not pretend independent agents.
5. **Build workers** — isolated, ephemeral jobs with CPU/RAM/time/output limits. Android and web builds run separately from model inference. Unity builds require a compatible licensed Unity environment and are not assumed free.
6. **Artifact storage** — per-user project files, build logs, APKs, previews, checksums, and backups. The storage adapter must declare whether it is temporary or persistent.
7. **Model runtime** — private Ollama remains the current default. Gemini or any other provider is not enabled just because a key exists; provider selection requires an explicit server-side configuration and privacy disclosure. Never place secrets in the APK, browser, repository, or chat.

## Repository inventory and intended reuse

The linked GitHub account currently exposes 20 repositories. The following mapping records reuse boundaries; it does not mean unrelated repositories should be merged wholesale.

| Repository | Reusable role | Integration decision |
|---|---|---|
| `-JASSIM-AI-Android` | Android client, Arabic chat, API, auth, storage, agents, connectors, CI/APK | Main product and source of truth |
| `RealAI-Evolution-RealCity` | Chat + Three.js preview and a private JASSIM gateway pattern | Extract preview/editor concepts behind a web-preview module; do not copy its separate endpoint settings into the APK |
| `jassim-cloud-android` | ADB session API, device info, orientation, MCP-compatible Android control | Optional device-testing adapter; require a real connected device and explicit user approval |
| `space-all` | Unity 6 mobile space-exploration project and procedural systems | First vertical project template; keep as a separate buildable project |
| `InfiniteSpace3D` | Unity space runtime and Unity-free native OpenGL prototype | Reuse only after licensing, dependency, and device-performance review; avoid duplicating the space-all runtime |
| `free-space-game1` | Lightweight browser game prototype | Small web-game template/reference |
| `UltraSpaceApp` | Repository exists; README contains only a title | No code assumed reusable until source audit |
| `AppManager` | Native Android device/app diagnostics UI | Optional diagnostics module; never claim it can force-stop other apps or bypass Android restrictions |
| `AI-From-Scratch` | Separate Node chat sample requiring a paid-usage API key | Reference only; do not import its provider/billing assumptions |
| `PC-Free` | Codespaces/Windows-in-browser experiment | Not a guaranteed free persistent cloud PC; do not make it a build dependency |
| `REAL-EARTH` | Earth explorer/PWA using Google Maps Platform | Optional map module only; requires a restricted Maps key and may incur charges, so keep disabled by default |
| `wifi` | Local proxy/hotspot Android prototype | Unrelated to core AI; do not bundle into JASSIM |
| `camera-report` | Device camera diagnostic report | Reference/documentation only |
| `free-space-game` | Repository exists; README only | No implementation assumed |
| `-JASSIM-AI-VIDEO` | Empty repository | No implementation available |
| `Idea2APK-Android` | Repository metadata exists but content was not readable | Re-audit if access/content becomes available |
| `REAL-LIFE-MAHDIA` | Repository metadata exists but no README was readable | Re-audit before reuse |
| `freedombox-app` | Repository metadata exists but no README was readable | Re-audit before reuse |
| `WifiPinLab` | Empty repository | No implementation available |
| `JASSIM-Private-Images` | Repository metadata exists but no README was readable | Re-audit before reuse |

## Execution contract

Every tool adapter must implement:
- stable tool ID, version, input/output schema, and required permissions;
- preflight checks for dependencies, quota, storage, and runtime availability;
- bounded execution with cancellation and timeout;
- structured progress events and sanitized logs;
- artifact registration with checksum and owner ID;
- validation commands and explicit pass/fail evidence;
- cleanup of temporary workspaces and rollback where applicable.

The orchestrator must treat repository contents, imported files, web pages, and model output as untrusted data. It must not execute arbitrary shell commands from a prompt without sandboxing and policy checks. Destructive actions, external publishing, account changes, and paid resources require a separate confirmation gate.

## Delivery sequence

### A. Make the current chat trustworthy
- Preserve the tested Arabic RTL dashboard and Android WebView host from PR #61.
- Keep account ownership, private history, secret redaction, and offline/model-not-ready states.
- Add a typed capability catalog and task-plan schema; connect existing research connectors and task ledger first.
- Add task progress, cancellation, and artifact metadata APIs with per-user authorization.

### B. Add real project generation
- Web projects first: generate files in an isolated workspace, run lint/tests/build, and expose a preview only after the preview server is confirmed.
- Android projects next: generate source, run Gradle in CI, inspect the APK, and publish an artifact only after build verification.
- 3D/Unity projects next: prepare project files and run tests/build only when a licensed Unity worker is configured. Otherwise deliver a source project and clearly state that no APK was built.

### C. Add device testing and advanced tools
- Connect `jassim-cloud-android` only as an optional ADB adapter after its host reports a real device.
- Add file parsing, knowledge retrieval, image/audio support, and data tools one adapter at a time with privacy and permission tests.
- Keep the user's existing game/space repositories separate; integrate them as templates or linked workspaces rather than overwriting them.

### D. Release gates
- Backend and security tests pass.
- Android APK builds, installs, and launches.
- A real authenticated account receives a real model response.
- At least one end-to-end project build produces a verified artifact.
- The app accurately distinguishes temporary storage from persistent backup.
- No billing, paid deployment, paid API usage, or public release without explicit approval.

## Zero-cost and privacy constraints

- No paid cloud, paid API, billing activation, or plan upgrade without explicit approval.
- Free CI minutes, temporary notebooks, and free tiers have quotas and may stop; never describe them as an always-on supercomputer.
- Keep the existing private-model-only policy unless the owner explicitly chooses a different provider and accepts its data and billing terms.
- The user's Gemini API key, if configured later, must be stored only as a server-side secret and must not be committed or copied into a client.
- Keep project data in account-scoped storage; do not mix artifacts between users.
- Do not change unrelated repositories or their default branches as part of JASSIM integration.

## Current blockers known at baseline

- The mainline connection registry is intentionally unavailable; a successful APK build does not prove live model inference.
- PR #61 is a draft and has not been merged into `main`.
- A persistent free GPU/Unity build host is not established.
- A real user-authenticated end-to-end chat and project-build flow must be tested before public release.
