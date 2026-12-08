# JASSIM AI — Development task log

Last updated: 2026-12-08
Working branch: `feature/supercomputer-chat-interface`
Pull request: #59

## Current baseline
- The Android app hosts the same Supercomputer dashboard through WebView.
- The private JASSIM backend remains the only inference runtime; Ollama is the private model engine.
- Dashboard navigation, chat, favorites, account settings, knowledge tools, and public data connectors are present.
- Agent cards are task presets routed through the same private model, not independent deployed agents.
- Chat attachments currently support TXT/Markdown/CSV/JSON text only; image attachments are not passed to the model because no verified vision request contract exists.

## Completed in this phase
- [x] Inspected the latest Android CI failure and identified the failing assertion: the Favorites view text was not visible immediately after a navigation tap.
- [x] Made Android UI smoke assertions refresh and poll the live accessibility hierarchy for up to 10 seconds before failing.
- [x] Added a 15-second timeout to dashboard API requests with an explicit timeout error.
- [x] Added a 30-second foreground-only refresh of backend and private Ollama health.
- [x] Added regression checks for request timeouts and periodic health monitoring.
- [x] Added structured health diagnostics separating API liveness, authentication configuration, Ollama reachability, model availability, model-loaded state, and inference readiness.
- [x] Added a live diagnostics panel in the systems view with separate status fields and a last-checked timestamp.
- [x] Added backend and dashboard regression tests for healthy, unavailable, and authentication-missing states.
- [x] Added a static interaction audit for all enabled HTML buttons; intentionally disabled controls are excluded until their feature becomes available.
- [x] Expanded chat text attachments to CSV and JSON while retaining the 30 KB file cap and 8,000-character message cap.
- [x] Expanded Android smoke coverage to exercise the images, agents, connectors, systems, chat, knowledge, favorites, and settings destinations.
- [x] Rewrote the four agent presets as distinct research, programming, data-analysis, and creative-production workflows with explicit evidence and execution boundaries.

## In progress
- [ ] Re-run Android CI and confirm the actual Favorites navigation interaction and screenshot capture.
- [ ] Complete automated interaction coverage for all remaining controls, separating UI navigation tests from actions that require a signed-in account or a live private model.
- [ ] Add a structured, persistent development-task ledger with status, timestamps, and failure evidence.
- [x] Expand diagnostics to distinguish API liveness, authentication configuration, Ollama reachability, configured model presence, loaded state, and inference readiness.
- [x] Convert the four visible agent presets into explicit role/task specifications with capability boundaries and regression coverage. They remain task profiles on one private model, not separate autonomous agents.
- [ ] Extend attachment support safely after defining and testing supported MIME types, size limits, and model input contracts. Keep image understanding disabled until a private vision-capable model is verified.

## Validation status
- Source changes were committed to the feature branch.
- The latest known CI run before these fixes failed during Android UI interaction: the Favorites empty-state text was not detected after the tap. The APK build and app launch had progressed far enough to show the app's MainActivity in the foreground.
- The timeout, polling, attachment, and diagnostics regression tests have been added. CI is running on the current branch; no final pass/fail result is claimed yet.
- No new emulator screenshot, successful CI run, or rebuilt APK is claimed yet.

## Constraints
- No public AI-provider fallback.
- No paid deployment or service activation without explicit approval.
- Do not expose API tokens in the dashboard or logs.
- Do not treat a successful API health response as proof that Ollama or the selected model is ready.
