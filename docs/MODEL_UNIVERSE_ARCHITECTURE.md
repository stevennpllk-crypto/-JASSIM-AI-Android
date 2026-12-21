# JASSIM AI UNIVERSE — Model Hub Architecture

Status: architecture proposal on an isolated feature branch. This document does not change the production inference policy or activate external providers.

## Product objective

Turn JASSIM AI into one Arabic-first workspace that can coordinate multiple specialist models, compare their outputs, and produce one verified answer. JASSIM CORE remains the single orchestration layer; the existing Android client, Arabic RTL dashboard, account memory, knowledge base, and private Ollama deployment remain the product foundation.

## Non-negotiable operating policy

- The current production inference engine remains private Ollama only.
- No hosted provider is called, probed, or used as a fallback.
- External-provider adapters may be designed behind disabled feature flags, but must remain unavailable until the owner explicitly changes the policy and supplies their own credentials.
- Never embed provider keys in Android, browser code, Git history, logs, or model prompts. Store credentials server-side only.
- No paid account, API usage, hosting, or deployment is initiated by this change.
- If the configured private model is unavailable, return a clear unavailable state; do not silently route to another service.

## Model Hub

Define a provider-neutral interface with these operations:

- `list_models()`: list configured models and capability metadata without contacting disabled providers.
- `health(model_id)`: report configured/available/unavailable/disabled; do not probe disabled providers.
- `generate(request)`: run only through an explicitly enabled provider.
- `capabilities(model_id)`: return declared text, vision, audio, coding, context, and tool-use capabilities.
- `estimate(request)`: report known local resource requirements; never invent a price or promise availability.

Initial provider: Ollama. Model IDs are deployment configuration, not hard-coded assumptions. Multiple Ollama models can be registered on the private host, subject to available RAM/VRAM and storage.

## Model routing

JASSIM CORE classifies each task into one or more capabilities:

- general conversation and Arabic writing
- reasoning and mathematics
- software engineering
- long-document analysis
- research synthesis
- image understanding (only when a private vision model is configured)
- audio tasks (only when private speech models are configured)

Routing order:
1. Respect the user's explicitly selected model.
2. Otherwise select a configured, healthy private model with the required capability.
3. If no model qualifies, explain which capability is missing.
4. Never change provider or send data externally as a fallback.

## Multi-model team workflow

The team mode is a staged workflow, not an uncontrolled broadcast:

1. Coordinator decomposes the request into bounded subtasks.
2. Specialist workers run only when a matching private model is configured.
3. Each worker returns its answer, model ID, elapsed time, and error/status metadata.
4. Evaluator compares claims, detects contradictions, and marks unsupported statements.
5. Synthesizer produces one Arabic response with uncertainty and source attribution.
6. User can inspect each worker result and rerun a selected stage.

Concurrency must be bounded by host capacity. The current single-generation default remains safe until load tests justify a higher limit.

## User interface

1. Unified Chat — one conversation surface, model selector, attachment control, streaming response.
2. Model Hub — registered models, capabilities, health, context limits, and local resource notes.
3. Team Run — coordinator and specialist stages with live status.
4. Compare — side-by-side outputs with a final synthesis.
5. Projects — files, task history, knowledge, and project-specific instructions.
6. Settings — privacy mode, model selection, memory controls, and server health.

Design: Arabic-first RTL, responsive mobile layout, dark navy foundation with restrained blue/violet accents, accessible contrast, and a compact mobile navigation.

## Data entities

- `model_registry`: id, provider, model_name, capabilities_json, enabled, visibility, config_version.
- `model_health`: model_id, state, checked_at, latency_ms, error_code.
- `orchestration_runs`: id, account_id, conversation_id, status, selected_mode, created_at, completed_at.
- `agent_tasks`: id, run_id, role, model_id, status, input_ref, output_ref, error_code, elapsed_ms.
- `model_feedback`: id, account_id, run_id, rating, issue_tags, created_at.

Secrets and raw credentials must not be stored in these tables. Keep account scoping on every user-owned record.

## Candidate model families to evaluate

The following are candidates for a periodically refreshed catalogue, not promises that they are installed, free, accessible, or enabled: OpenAI GPT family, Anthropic Claude family, Google Gemini family, xAI Grok family, DeepSeek, Alibaba Qwen, Moonshot Kimi, Mistral, and Meta Muse/Llama families.

The production implementation must use exact model IDs from provider documentation and only after the owner explicitly authorizes a provider. The first milestone remains multi-model orchestration across locally configured Ollama models.

## Delivery milestones

- M0 — document and preserve existing private inference policy.
- M1 — inspect existing API and add typed model registry abstractions without changing current chat behavior.
- M2 — implement Ollama model discovery/configuration and health states.
- M3 — implement capability-aware routing and bounded concurrency.
- M4 — implement team runs, worker evidence, and synthesis.
- M5 — add Model Hub and Team Run UI to the existing Arabic dashboard.
- M6 — integrate the Android client with the same APIs.
- M7 — add tests for disabled-provider isolation, no-fallback behavior, account isolation, timeout, cancellation, and partial worker failure.

## Acceptance criteria

- Existing chat behavior remains compatible.
- With Ollama unavailable, chat reports unavailable and no external request is made.
- Disabled providers are never contacted.
- A run records which configured model performed each task.
- Team mode can tolerate one worker failure and clearly mark partial results.
- User data and credentials remain isolated and server-side.
- All existing backend, Android build, and security tests continue to pass.

## Scope of this change

This is a design checkpoint only. It does not claim that model integrations, live model availability, Android UI, or deployment have been implemented. The next code change must begin by inspecting the current backend and tests on this branch.
