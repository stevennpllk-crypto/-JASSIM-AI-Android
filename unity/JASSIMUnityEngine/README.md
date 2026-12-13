# JASSIM Unity Engine — Unity 6 foundation

This directory is the initial Unity project scaffold for the JASSIM Unity Engine.

## Scope in this commit

- Unity 6 project metadata and a minimal package manifest.
- A typed command/job model.
- An allow-listed command validator with bounded identifiers and payload size.
- A transport interface so the Unity runtime cannot silently invent a backend endpoint.

## Deliberate integration boundary

The current Python backend does not yet expose an authenticated, account-owned engine-job API. Therefore this scaffold does **not** send commands to a guessed URL, does not store API tokens in Unity preferences, and does not claim to generate or build games yet.

The next integration stage must implement and test the server-side job contract first: authenticated submission, per-account ownership, durable queue state, cancellation, bounded payloads, audit events, and downloadable build artifacts. A Unity transport can then be added against that verified contract.

## Open in Unity

Open this folder with a Unity 6 editor. The project version is a baseline marker; Unity Hub may prompt to select or install a compatible Unity 6 editor. No editor build or Android player build is claimed by this repository scaffold.

## Engine job API contract

The Unity client submits authenticated jobs to `POST /api/engine/jobs` and polls
`GET /api/engine/jobs/{jobId}`. Both require the user's normal bearer session.
The response shape is `{"job": {...}}`.

A trusted server-side worker can claim work through
`POST /internal/engine/jobs/claim` and report completion through
`POST /internal/engine/jobs/{jobId}/complete`. These private endpoints require
the separate `JASSIM_WORKER_TOKEN` environment secret and must only be called
over HTTPS. Never put that worker token in the Android app or Unity project.

The queue protocol, trusted Python worker, and Unity Editor batch entrypoint are implemented.
The worker is not hosted or activated yet: it requires a machine with Unity 6 and Android
Build Support, a valid Unity activation, and the HTTPS API plus worker secret configured.
Until that machine is online, accepted jobs remain queued. APKs are currently written to
the worker's local artifact directory; a secure artifact upload/download endpoint is still
needed before the Android app can provide a downloadable APK.

## Procedural scene foundation

`SceneTemplateBuilder` can create bounded Unity primitive scenes from a typed
`SceneSpec`. It permits only Cube, Sphere, Capsule, Cylinder and Plane objects,
limits a scene to 128 objects, bounds transforms, and rejects invalid input before
changing the current generated scene. This is a deterministic starter generator;
it is not yet an AI asset generator and does not create photorealistic imported
models or textures.

## Unity job runner

Attach `EngineApiClient` and `EngineJobRunner` to a scene object, assign the
client reference, then configure the client with the JASSIM HTTPS API URL and
the signed-in user's bearer session token. Call `EngineJobRunner.Submit` with
a project ID, one of the allow-listed operations, and an `EnginePayload`.
Subscribe to `OnJobUpdated` for queued/running/succeeded/failed updates and
`OnError` for transport or timeout errors. The runner polls sequentially,
stops on terminal status, and disposes its cancellation resources.

This client-side runner only submits and monitors jobs. It does not execute Unity
Editor builds on the server. A separately deployed trusted worker with Unity
Editor and Android Build Support is still required to claim and execute jobs.
