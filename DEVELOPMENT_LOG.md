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
- [x] Inspected Android CI run 47967515526: backend tests, private Ollama image/runtime checks, dashboard validation, private-model readiness, and debug APK compilation all passed. The emulator launched the app and passed knowledge, chat, favorites, and settings interactions; the remaining failure was the images sidebar control being outside the current mobile WebView viewport after closing settings.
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

- [x] Decoupled verified APK packaging/upload from emulator smoke success so a UI-test failure no longer suppresses an otherwise valid debug APK artifact.
- [x] Corrected the mobile sidebar layout: a legacy `display:block` override had disabled horizontal flex scrolling, clipping later navigation buttons outside the viewport. Added a final mobile flex/overflow override and an emulator swipe retry for off-screen destinations.

## In progress
- [ ] Re-run Android CI to verify the corrected horizontally scrollable mobile sidebar, remaining workspace interactions, screenshot capture, APK package verification, and artifact upload.
- [ ] Complete automated interaction coverage for all remaining controls, separating UI navigation tests from actions that require a signed-in account or a live private model.
- [ ] Add a structured, persistent development-task ledger with status, timestamps, and failure evidence.
- [x] Expand diagnostics to distinguish API liveness, authentication configuration, Ollama reachability, configured model presence, loaded state, and inference readiness.
- [x] Convert the four visible agent presets into explicit role/task specifications with capability boundaries and regression coverage. They remain task profiles on one private model, not separate autonomous agents.
- [ ] Extend attachment support safely after defining and testing supported MIME types, size limits, and model input contracts. Keep image understanding disabled until a private vision-capable model is verified.

## Validation status
- Source changes were committed to the feature branch.
- CI run 47967515526 (commit 0a57609386fa3c8715dbdd8cb0cc7ca3bebc52fe) completed with failure at the Android smoke test. All stages through debug APK compilation passed. The app installed and launched; knowledge, chat, favorites, and settings taps passed. The images navigation tap failed because the page remained scrolled below the sidebar. The scroll-to-top retry alone was insufficient: UI hierarchy showed later sidebar buttons at zero-sized bounds because the legacy mobile CSS forced the sidebar to block layout. A final CSS override restores the horizontal flex rail, and the smoke test now swipes the rail to reveal clipped controls. These corrections are pending CI verification. APK verification and upload were moved directly after compilation, before emulator testing, so build output remains available when UI smoke testing fails.
- APK package verification and APK upload were skipped because the smoke step failed. No downloadable APK or successful screenshot is claimed.
- No physical-device test or live emulator video stream is available.

## Constraints
- No public AI-provider fallback.
- No paid deployment or service activation without explicit approval.
- Do not expose API tokens in the dashboard or logs.
- Do not treat a successful API health response as proof that Ollama or the selected model is ready.
