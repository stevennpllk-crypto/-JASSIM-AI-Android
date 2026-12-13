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
