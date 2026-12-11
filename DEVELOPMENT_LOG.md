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
- [x] Android CI run 48115335287 (commit 9f58ba1bbd451fc3c5ff4a728a6e7fb6b34d3a6c) completed successfully. The APK built and passed package verification; the emulator installed and launched it, exercised the images, agents, connectors, systems, knowledge, chat, favorites, and settings destinations, and captured screenshot/UI-hierarchy evidence.
- [x] Fixed the mobile RTL navigation rail by trying both physical swipe directions and checking live accessibility bounds after each gesture. The emulator reached the previously clipped image-studio and agents controls.
- [x] Added an authenticated, account-scoped development task ledger backed by SQLite/PostgreSQL schema support. Tasks carry title, description, status, evidence, created/updated timestamps; API validates fields, caps tasks per account, and scopes reads/updates to the authenticated owner.
- [x] Added dashboard UI to create tasks, view the saved ledger, and update task status. Task content is rendered through textContent, not HTML injection.
- [x] Added backend tests for persistence, account isolation, status updates, field validation, and per-account task limits, plus dashboard contract checks.
- [x] Extended Android smoke coverage to verify the task ledger heading and its signed-out account gate without mutating user data.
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
- [ ] Run CI for the new task-ledger API, database schema, dashboard UI, and extended Android smoke assertion.
- [ ] Expand automated interaction coverage from primary navigation to every enabled control, separating actions requiring account authentication or a ready private model.
- [ ] Add safe diagnostic repair recommendations; do not restart services or modify user data automatically.
- [x] Expand diagnostics to distinguish API liveness, authentication configuration, Ollama reachability, configured model presence, loaded state, and inference readiness.
- [x] Convert the four visible agent presets into explicit role/task specifications with capability boundaries and regression coverage. They remain task profiles on one private model, not separate autonomous agents.
- [ ] Extend attachment support safely after defining and testing supported MIME types, size limits, and model input contracts. Keep image understanding disabled until a private vision-capable model is verified.

## Validation status
- CI run 48115335287 (commit 9f58ba1bbd451fc3c5ff4a728a6e7fb6b34d3a6c) completed successfully. Backend tests, private Ollama runtime checks, dashboard validation, private-model readiness, APK compilation/package verification/upload, KVM, Android emulator install/launch, navigation interactions, and screenshot/UI hierarchy capture all passed.
- The emulator log explicitly verified the page states "استوديو الصور الذكي", "مركز الوكلاء", "مركز الموصلات العالمية", and "اتصال الخادم", as well as knowledge, chat, favorites, and settings. The screenshot and UI hierarchy were uploaded as artifacts. This is emulator evidence, not a physical-device test or live video stream.
- APK artifact: `JASSIM-AI-debug-APK`, artifact ID `16193136063`, 1,172,434 bytes. Visual evidence artifact ID `16192043637`; diagnostics artifact ID `16193198058`.
- The latest task-ledger changes are newer than that successful run and are awaiting a fresh CI result. Do not claim those changes are tested until the new run finishes.
- PR #59 remains open and unmerged.

## Constraints
- No public AI-provider fallback.
- No paid deployment or service activation without explicit approval.
- Do not expose API tokens in the dashboard or logs.
- Do not treat a successful API health response as proof that Ollama or the selected model is ready.

## 2026-12-09 — Account-backed conversation history

- [x] Added a conversation-history drawer to the dashboard, with search, open, delete, and new-conversation actions.
- [x] Connected the drawer to the authenticated `/api/conversations` and `/api/history` endpoints; deletion uses the account-scoped conversation DELETE route.
- [x] Persisted the active conversation ID in the current browser tab so a reload does not silently switch to a new conversation.
- [x] Added dashboard contract coverage for the history controls, endpoint wiring, and conversation ID persistence.
- [x] Kept the existing profile avatar asset unchanged.
- [x] First CI attempt exposed an incorrect static-test assumption: `/api/history` is handled by the authenticated history fallback after the explicit `/api/conversations` branch, not by a separate `parsed.path ==` branch.
- [x] Corrected the contract test to verify the route allow-list and account-scoped `history(...)` call.
- [ ] Await CI rerun for the corrected contract test and full Android build/emulator checks.

## 2026-12-09 — Emulator composer accessibility regression

- [x] Inspected failed Android emulator run 48186971632. APK installed and the dashboard rendered; failure was the smoke test searching for the visual glyph `＋` as a clickable text node.
- [x] The live Android accessibility hierarchy exposes the actual button label `إضافة مرفق أو أداة`, not the decorative plus glyph. Updated both composer-menu taps to use that stable accessible label.
- [x] Added a regression test to prevent the emulator script from reverting to the decorative glyph selector.
- [ ] Await CI rerun. The prior run's backend tests, private Ollama image/readiness checks, JavaScript/assets validation, APK build/package verification, and artifact upload passed; the emulator interaction test failed at this selector.


## 2026-12-09 — Validated specialist modes on the private model

- [x] Confirmed the four agent cards were prompt shortcuts only; they did not send a structured mode to the backend.
- [x] Added a backend allow-list for general, research, coding, analysis, and creative modes. Unknown/non-string modes are rejected.
- [x] Routed the selected mode into both streaming and non-streaming Ollama system prompts; the base JASSIM system/safety prompt is retained.
- [x] Connected the four dashboard cards to their explicit mode IDs and included the selected ID in the authenticated chat request.
- [x] Added unit and dashboard contract tests. These are specialist instruction profiles on one private model, not separate models or autonomous multi-agent execution.
- [ ] Await the next CI run, including APK and emulator interaction checks.


## 2026-12-09 — Specialist-mode CI regression correction

- [x] The first CI run for specialist modes executed 101 backend tests; 100 passed and one legacy privacy contract failed because it expected the old one-argument Ollama call.
- [x] Updated the privacy contract to assert the validated agent-mode argument while preserving the private-Ollama-only requirement.
- [ ] Await rerun of the full backend, APK, and Android emulator workflow.


## 2026-12-09 — Research chat end-to-end verification

- [x] Confirmed the completed CI run tested the live public connector, private Ollama readiness, APK build, and real Android emulator interactions.
- [x] Added a separate end-to-end integration smoke test that starts the authenticated JASSIM backend against a disposable Ollama-compatible test server, sends a research-mode chat request through the real HTTP API, and verifies that live Wikipedia/Crossref references and the validated research-mode prompt reach the inference request.
- [x] Removed an unused test-module import and corrected newline framing in the optional streaming fixture.
- [ ] Await the CI result for this new end-to-end research-chat test and the full APK/emulator workflow.
- [ ] The disposable inference server validates request routing and prompt composition; it is not a substitute for a real user chat against the private production Ollama model. The workflow's private readiness probe remains a separate check.


## 2026-12-09 — Recoverable emulator launcher ANR

- [x] Inspected CI run 48253179721: backend tests (103), live public research connectors, research-chat HTTP integration, private Ollama runtime/readiness, APK build/package verification/upload, and app process launch all passed.
- [x] Identified the emulator smoke failure from its captured accessibility hierarchy: a system dialog stated "Pixel Launcher isn't responding" and obscured the JASSIM WebView. This was an emulator launcher ANR, not a JASSIM process crash.
- [x] Updated the smoke test to detect only that specific Pixel Launcher dialog and choose its "Wait" action before retrying dashboard detection. JASSIM errors remain fatal.
- [x] Increased the test AVD's guest memory and CPU allocation to reduce cold-start pressure.
- [ ] Await CI rerun to verify dashboard rendering and the full interaction suite after this recovery change.
- [ ] The Redmi A3x physical device remains untested; emulator evidence does not substitute for a device test.

## 2026-12-10 — CI run 48628343405

- Commit: `96ace081e04e42a2cb608f88492ab6c8dd926e4d`.
- GitHub Actions build job: **success**. The opt-in signed-release job was **skipped**, as intended while release signing is not configured.
- Pre-build diagnostics: 17 checks, 0 errors, 1 warning. The warning is that the pre-build diagnostic process did not find `adb` on PATH; the dedicated Android emulator smoke job later installed/used its Android SDK tooling and completed successfully.
- Post-build diagnostics: 9 checks, 0 errors, 0 warnings. APK integrity passed; APK size 1,220,421 bytes.
- Post-run diagnostics: 12 checks, 0 errors, 0 warnings. Private API `/health` and `/ready` returned HTTP 200 and reported the private Ollama engine reachable with its model ready.
- Emulator smoke evidence: passed (exit code 0). Verified APK installation and foreground activity, WebView rendering, navigation controls, attachment button opening the Android system file picker, voice-button tap without UI regression, chat composer input, and unauthenticated account gate. This does **not** prove real speech transcription, successful file upload to the backend, or a completed Google sign-in.
- Google sign-in remains disabled until the deployment owner sets `GOOGLE_OAUTH_CLIENT_ID` and authorizes the exact HTTPS JavaScript origin in Google Cloud.
- Release signing remains opt-in and skipped until the owner configures the repository signing secrets and enables `ENABLE_SIGNED_RELEASE`.
- Pull request #59 remains a draft targeting `feature/observability-request-ids`; it has not been merged into `main`.



## 2026-12-10 — CI run 48645920807: Google OAuth disabled-path regression

- Commit: `4ed0e8ad68029bb2ead38c1810977149e12516e3`.
- GitHub Actions build job: **success**; no failed steps. The opt-in signed-release job was **skipped**, because release signing is not configured/enabled.
- Added an HTTP-level regression test proving that `POST /api/auth/google` returns HTTP 503 with `google_sign_in_not_configured` when `GOOGLE_OAUTH_CLIENT_ID` is absent. The test uses a placeholder credential only; it does not validate a real Google token or enable Google sign-in.
- CI artifacts were produced: `JASSIM-AI-debug-APK`, `JASSIM-Android-emulator-visual-evidence`, `JASSIM-Deep-Diagnostics-Report`, and `JASSIM-Android-emulator-diagnostics` (all reported unexpired at inspection time).
- PR #59 remains open and draft, targeting `feature/observability-request-ids`; no merge to `main` was performed.
- Remaining validation: real Google OAuth configuration and sign-in, end-to-end attachment upload, actual speech transcription, and signed Release packaging.


## 2026-12-10 — CI run 48649599171: Android smoke and diagnostics verified

- Commit: `08b8bfffdc41eac08e54be47f0b68851ccf3f372`.
- GitHub Actions build job: **success**; signed-release job: **skipped** (release signing is not configured/enabled).
- Pre-build diagnostics: 17 checks, 0 errors, 1 warning (`adb` absent during the pre-build phase). The Android smoke job subsequently installed/used SDK ADB successfully.
- Post-build diagnostics: 9 checks, 0 errors, 0 warnings. APK integrity passed; APK size 1,220,419 bytes.
- Post-run diagnostics: 12 checks, 0 errors, 0 warnings. Private API `/health` and `/ready` both returned HTTP 200; private Ollama was reachable and its configured model was ready.
- Android emulator smoke: passed, exit code 0. Verified APK installation and foreground activity, WebView rendering, navigation/workspace/return-to-chat controls, Android system file picker opening from attachment control, voice-control tap without UI regression, chat composer input, and unauthenticated account gate. Screenshot and UI hierarchy were captured.
- Not covered by this smoke test: completed file upload and model ingestion, actual speech recognition/transcription, real Google OAuth sign-in, and signed Release packaging.
- APK artifact `JASSIM-AI-debug-APK` downloaded and integrity-checked locally; SHA-256: `3a14d1346cc5267fef6b4299d9b244960f80ee795c0a0c5fcb6e42fc4c251d41`.
- PR #59 remains open and draft; no merge to `main` was performed.


## 2026-12-11 — Parallel completion batch registered

- [x] Created tracking issue #60 to register all remaining workstreams: UI interaction/accessibility; account and OAuth edge cases; attachments and voice; reliability/security; knowledge/tools; model benchmarks; and self-hosted operations/release readiness.
- [ ] Start independent validation lanes together where possible; APK build precedes emulator smoke, and live OAuth/production checks remain gated on valid external configuration.
- [ ] Expand supported attachment handling beyond text only after defining bounded PDF/DOCX extraction and adding security tests.
- [ ] Verify real voice transcription separately from merely tapping the microphone control.
- [ ] Complete the all-enabled-controls audit and diagnostic repair recommendations; recommendations must not mutate services or user data automatically.
- [ ] Complete account isolation, redacted observability, backup/restore, knowledge citations, conversation search/export, and model benchmark evidence.
- [ ] Keep PR #59 as Draft; do not merge, deploy paid resources, or claim a workstream complete without evidence.

The current CSV/JSON MIME picker fix is committed as `52dceb895d8742d4678483a4301296f958a17b8c`. Its CI run `48686798924` was still in progress at batch registration; do not overwrite its result with assumptions.
