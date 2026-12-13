# JASSIM trusted Unity worker

This worker consumes the authenticated internal queue and runs Unity Editor in batch mode.
It must run on a trusted machine with Unity 6 and Android Build Support installed.

## Required environment

- `JASSIM_API_URL`: HTTPS base URL of the JASSIM API.
- `JASSIM_WORKER_TOKEN`: server-side worker secret. Never place it in Android, Unity assets, or source control.
- `UNITY_EDITOR`: absolute path to the Unity Editor executable.
- `JASSIM_UNITY_PROJECT`: absolute path to this repository's `unity/JASSIMUnityEngine` project.

Optional: `JASSIM_WORKER_POLL_SECONDS` (default 5), `JASSIM_UNITY_TIMEOUT_SECONDS` (default 1800), and `JASSIM_ARTIFACT_DIR` (default ./artifacts).

Run with Python 3.10+: `python worker/unity_worker.py`.

The worker processes one job at a time and uses a fixed Unity executable argument list; it never invokes a shell or executes user-provided commands. The Unity Editor entrypoint supports starter project creation, bounded primitive scene generation, project validation, and Android player builds.

## Important deployment boundary

This is a worker implementation, not a hosted worker. It remains offline until an operator installs Unity 6 plus Android Build Support, supplies a valid Unity Personal/organization activation on that machine, and configures the HTTPS API URL and worker token. Do not put secrets in the repository.

Android APKs are currently built into the worker's local artifact directory. A secure artifact-upload/download endpoint is still required before the app can offer a downloadable APK link. A successful local build must not be described as a downloadable artifact.
