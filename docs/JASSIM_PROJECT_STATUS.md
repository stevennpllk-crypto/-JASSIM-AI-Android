# JASSIM AI + Unity Super Engine — Project Status

Last verified: 2026-12-19

## Product direction
- One Android application: `com.jassim.ai`.
- Arabic-first JASSIM AI workspace integrated with the Unity 3D editor and Astra task coordination.
- Unity 6 is the intended trusted editor/build toolchain.
- Inference remains private Ollama only; no external AI provider or fallback.
- No paid hosting, GPU, or production deployment is enabled without approval.

## Active integration review
- PR #64: unified JASSIM AI + Unity workspace; base `release/supercomputer-mainline`; open draft.
- PR #71: Astra Core console, planner UI/API, policy checks, and local Three.js bundle; base `feature/unified-jassim-ai-unity-studio`; open draft.
- PR #71 latest inspected head: `3244d80a53eeb52028433e236b869e51e4ef1451`.
- These changes are in review branches; they are not yet merged into the release or default branch.

## Implemented in the review branches
- Embedded Arabic-first AI workspace using the existing authenticated `POST /api/chat`.
- Unity scene planning through private Ollama, bounded scene schemas, and a trusted Unity worker queue.
- Astra task broker with four logical roles, user-scoped tasks, expiring leases, heartbeats, retries, cancellation, SQLite support, and PostgreSQL integration.
- Authenticated Astra API for status, agents, task listing, creation, claims, heartbeats, completion, failure, and cancellation.
- Central task planner through authenticated `POST /api/plan`; plans specify agent role, suggested read-only connector, risk, approval policy, and acceptance criteria.
- Astra UI previews plans and submits only steps marked `automatic`; missing-input plans are not queued, and confirmation/blocked steps remain out of the queue.
- High-risk and critical steps are forced to require confirmation if the model tries to mark them automatic.
- Three.js r160, OrbitControls, and GLTFLoader are bundled locally under Android assets; the 3D editor no longer relies on a runtime Three.js CDN.
- Optional PostgreSQL + four Astra worker Compose services, private deployment documentation, and backup/restore scripts.
- SpawnDroid cloud smoke test is opt-in, so an external HTTP 401 cannot block the core build.

## Verification status
- The unified Android source validation, backend tests, research-chat checks, Compose validation, PostgreSQL integration tests, and Android APK shell build passed on an earlier PR #71 head.
- A PR #71 emulator run rendered the 3D scene and logged `3D renderer ready. GLB loader enabled.`; the smoke test failed because it asserted a different status string. The assertion was corrected to match the UI evidence.
- The latest PR #71 CI run for head `3244d80a53eeb52028433e236b869e51e4ef1451` was pending at the last check; do not treat its APK or emulator run as verified yet.
- No active private Ollama host, provisioned GPU, or compatible Unity 6 + Android Build Support worker host has been proven online.
- The Android emulator test is not a substitute for verifying on the user's Redmi device.

## Runtime boundary
Queue acceptance is not task completion. Astra workers currently produce proposals/reports only; they do not run arbitrary shell commands or generated code. A compatible Unity worker must be online before a Unity job can build an APK. Do not expose worker tokens or credentials to Android clients.

## Google Drive backup status
Drive synchronization is not completed. GitHub remains the working source of truth until an actual Drive upload is performed and verified.

## Next steps
1. Finish PR #71 CI on the latest head, including planner unit/API tests and the Android emulator smoke test.
2. Merge PR #71 into PR #64 only after all required checks pass.
3. Complete PR #64 validation and review before merging into `release/supercomputer-mainline`.
4. Reconcile the release branch with the mainline preparation PR before merging to the default branch.
5. Connect a private Ollama host and a compatible Unity 6 worker host only when a suitable free/approved host is available.
6. Verify worker heartbeats, authenticated chat, Astra task lifecycle, actual Unity build completion, and APK installation on a real Android device.
7. Perform and verify a separate Drive backup when a supported upload connection is available.
