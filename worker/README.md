# JASSIM trusted Unity worker

This worker consumes the authenticated internal queue and runs Unity Editor in batch mode. It must run on a trusted machine with the exact Unity 6 Editor version required by `unity/JASSIMUnityEngine/ProjectSettings/ProjectVersion.txt`, plus Android Build Support, Android SDK & NDK Tools, and OpenJDK.

## Required environment

- `JASSIM_API_URL`: HTTPS base URL of the JASSIM API.
- `JASSIM_WORKER_TOKEN`: server-side worker secret. Never place it in Android, Unity assets, or source control.
- `UNITY_EDITOR`: absolute path to the Unity Editor executable.
- `JASSIM_UNITY_PROJECT`: absolute path to the Unity project.
- `JASSIM_ARTIFACT_DIR`: writable artifact/cache directory.

Optional: `JASSIM_WORKER_POLL_SECONDS` (default 5), `JASSIM_UNITY_TIMEOUT_SECONDS` (default 1800).

Run from the repository root with Python 3.10+: `python3 -m worker.unity_worker`. For a repeatable dedicated Linux host installation, follow [host deployment](host/README.md).

The worker processes one job at a time and uses a fixed Unity executable argument list; it never invokes a shell or executes user-provided commands. It supports the allow-listed engine operations: starter project creation, bounded scene generation, project validation, and Android player builds. Generated scenes are stored under a sanitized per-project directory (`Assets/JASSIMGenerated/<project_id>/`), and Android build jobs select that project's named scene instead of relying on whichever scene a previous account last opened. This prevents one queued project's build from accidentally packaging another project's most recently generated scene.

## Unity Player package gate

Before upload, every `build.android` result is opened as an APK/ZIP and checked for intact entries, `AndroidManifest.xml`, `classes.dex`, at least one ABI-specific `libunity.so`, and Unity player data under `assets/bin/Data/` (`globalgamemanagers` or `boot.config`). A generic Android/WebView editor-shell APK is rejected and is never accepted as a successful Unity game build. The validator also rejects duplicate or unsafe ZIP paths, encrypted entries, unsupported ABI library paths, excessive entry counts, and declared expanded sizes beyond its limits before decompressing archive contents. The editor-shell APK built by the Android Gradle workflow is a separate test artifact, named `JASSIM-UNITY-SUPER-ENGINE-editor-shell-APK`.

## Artifact transfer

For Android builds, the worker verifies the resulting APK is present and within the configured size limit, uploads it over HTTPS to the authenticated internal artifact endpoint, and only then reports success. The backend stores the APK with a SHA-256 digest and restricts downloads to the account that owns the completed job. A local APK without a confirmed upload is not a successful downloadable build.

GLB inputs are fetched through the worker-only endpoint, checked against the server-provided SHA-256 digest, validated as GLB 2.0, and cached in the worker artifact directory before Unity receives local file URIs.

## Deployment boundary

This is a worker implementation, not a hosted worker. It remains offline until an operator supplies a compatible computer, installs and activates Unity 6 plus the Android modules, and configures the HTTPS API URL and matching server-side worker token. Unity licensing must be valid for the identity running the Editor. Do not put secrets or license files in the repository. Cloud hosting may incur charges and is not provisioned automatically.
