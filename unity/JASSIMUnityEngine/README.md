# JASSIM Unity Engine — Unity 6 foundation

This directory contains the Unity 6 project scaffold and the client-side job runner for JASSIM.

## Implemented

- Unity 6 project metadata and package manifest.
- Typed engine job and payload contracts with allow-listed operations and bounded inputs.
- Authenticated job submission through `POST /api/engine/jobs` and account-scoped polling through `GET /api/engine/jobs/{jobId}`.
- A durable backend queue with queued/running/succeeded/failed states and stale-worker recovery.
- Private worker endpoints protected by the separate `JASSIM_WORKER_TOKEN`.
- Account-scoped GLB binary storage with SHA-256 verification.
- Account-scoped APK storage, SHA-256 integrity verification, and authenticated download through `GET /api/engine/jobs/{jobId}/artifact`.
- A trusted Python worker that fetches verified GLB assets, invokes Unity Editor in batch mode, uploads APK artifacts over HTTPS, and reports job completion.
- A deterministic bounded primitive-scene generator and runtime GLB loading foundation.
- Runtime orbit camera controls for generated scenes: one-finger/mouse drag to orbit and two-finger pinch or mouse wheel to zoom.

## What is not yet operational

The worker code is present but is **not hosted or activated**. No live Unity Editor build has been verified yet. A compatible host must be supplied, Unity 6 and Android Build Support installed and activated, and the worker configured with the HTTPS API URL and matching server-side token. Until that worker is online, submitted engine jobs remain queued.

The scene generator currently creates bounded primitive geometry. It is not yet a photorealistic AI asset generator and does not automatically create high-detail planetary models, textures, or complete games.

## Open in Unity

Open this folder with a compatible Unity 6 editor. The required editor version is recorded in `ProjectSettings/ProjectVersion.txt`. Install Android Build Support, Android SDK & NDK Tools, and OpenJDK for that exact editor before attempting Android player builds.

## Engine job API contract

The signed-in Unity client submits jobs to `POST /api/engine/jobs` and polls `GET /api/engine/jobs/{jobId}`. Both require the user's normal bearer session. The response shape is `{"job": {...}}`.

A trusted worker claims work through `POST /internal/engine/jobs/claim`, uploads an APK to `PUT /internal/engine/jobs/{jobId}/artifact`, and reports completion through `POST /internal/engine/jobs/{jobId}/complete`. These private endpoints require the separate `JASSIM_WORKER_TOKEN` and HTTPS. Never put this worker token in the Android app, Unity project, or client-side configuration.

The backend stores completed APKs with a SHA-256 digest and permits downloads only to the account that owns the job. A successful Android build is not considered downloadable until the worker confirms the artifact upload.

## Procedural scene foundation

`SceneTemplateBuilder` creates bounded Unity primitive scenes from a typed `SceneSpec`. It permits only Cube, Sphere, Capsule, Cylinder and Plane objects, limits a scene to 128 objects, bounds transforms, and rejects invalid input before changing the current generated scene. This is a deterministic starter generator, not an AI asset generator.

## Unity job runner

Attach `EngineApiClient` and `EngineJobRunner` to a scene object, assign the client reference, and configure the client with the JASSIM HTTPS API URL and signed-in user's bearer session token. Call `EngineJobRunner.Submit` with a project ID, an allow-listed operation, and an `EnginePayload`. Subscribe to `OnJobUpdated` for queued/running/succeeded/failed updates and `OnError` for transport or timeout errors.

The client submits and monitors jobs. Actual Editor execution and Android packaging occur only on the separately deployed trusted worker described in `worker/README.md` and `worker/host/README.md`.
