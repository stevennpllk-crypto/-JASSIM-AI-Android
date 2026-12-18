# Changelog

## 2026-12-14
- Added `docs/JASSIM_PROJECT_STATUS.md` documenting the unified JASSIM AI + Unity Super Engine architecture, current PR state, verified checks, runtime boundaries, and Google Drive backup status.
- Recorded that the unified AI/Unity contract workflow passed on the inspected head.
- Recorded that the Android build workflow failed on the inspected head and must be repaired before claiming a fresh APK.
- Recorded that Drive upload is not yet verified; GitHub remains the working source of truth.

## 2026-12-19
- Added Astra Core task coordination APIs and authenticated account-scoped task management.
- Added central task planning with risk/approval validation; only automatic steps can be queued as worker proposals.
- Added planner API tests and high-risk approval-policy tests.
- Added an Astra planning and worker-status console to the Android Unity workspace.
- Bundled Three.js r160, OrbitControls, GLTFLoader, and their MIT license into app assets to remove runtime CDN dependency.
- Corrected the Android emulator smoke assertion to check the actual WebGL renderer message captured in the UI hierarchy.
- Added optional PostgreSQL/worker deployment overlays and operational documentation; no external server was provisioned.
- The latest planner build and emulator results are still pending. See `docs/JASSIM_PROJECT_STATUS.md`.
