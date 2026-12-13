# JASSIM Unity Worker — dedicated Linux host

This is the deployment layer for the existing trusted worker in `worker/unity_worker.py`. It does **not** bundle Unity Editor or bypass Unity licensing. Unity is proprietary software and must be installed and activated by the machine operator using Unity Hub and a valid Unity Personal or organization entitlement.

## Host requirements

- A dedicated Ubuntu 22.04/24.04 x86-64 machine (or compatible Debian-based Linux host).
- Enough disk for Unity 6, Android SDK/NDK, OpenJDK, Unity's project Library cache, and APK artifacts. Keep at least 80 GB free before installing.
- Python 3.10+.
- Unity Editor version matching `unity/JASSIMUnityEngine/ProjectSettings/ProjectVersion.txt`.
- Unity Android Build Support, Android SDK & NDK Tools, and OpenJDK modules for that exact Editor version.
- Outbound HTTPS access to the JASSIM API. No inbound port is required.

A GPU is not required for batch-mode Android builds. Do not use the phone as the build host.

## 1. Install Unity 6

Install Unity Hub from Unity's official distribution, sign in, and install the exact Editor version recorded in `ProjectVersion.txt`. In Unity Hub's module selection, include:

1. Android Build Support
2. Android SDK & NDK Tools
3. OpenJDK

Activate Unity Personal (or the organization's valid license) through Unity Hub. Do not copy license files from another machine or commit them to this repository. If the project version changes, install the matching Editor version before accepting build jobs.

## 2. Prepare the worker checkout

Clone this repository on the host and check out `release/supercomputer-mainline`. From the repository root:

```bash
sudo apt-get update
sudo apt-get install -y python3 python3-venv ca-certificates
sudo bash worker/host/install-service.sh "$PWD"
```

The installer creates the unprivileged `jassim-worker` account, copies only the worker code and Unity project into `/opt/jassim-worker`, and installs a hardened systemd service. It does not install Unity, activate a license, create API credentials, or start a paid service.

## 3. Configure the secret

Create `/etc/jassim-unity-worker/worker.env` as root with these values. Use mode `0640` and group `jassim-worker` so the service can read it while other users cannot:

```ini
JASSIM_API_URL=https://YOUR-JASSIM-API-HOST
JASSIM_WORKER_TOKEN=PASTE_THE_SERVER_SIDE_WORKER_TOKEN
UNITY_EDITOR=/opt/unity/Editor/Unity
JASSIM_UNITY_PROJECT=/opt/jassim-worker/unity/JASSIMUnityEngine
JASSIM_ARTIFACT_DIR=/var/lib/jassim-unity-worker/artifacts
JASSIM_WORKER_POLL_SECONDS=5
JASSIM_UNITY_TIMEOUT_SECONDS=1800
```

Use the actual HTTPS API origin and the same worker token configured on the backend. The installer intentionally cannot mint or discover this token. Never paste the token into chat, source files, GitHub Actions logs, the Android app, or a public issue. Do not use an HTTP URL, public tunnel without HTTPS, or a token shared with a user account.

Set ownership and permissions:

```bash
sudo install -d -o root -g jassim-worker -m 0750 /etc/jassim-unity-worker
sudo chown root:jassim-worker /etc/jassim-unity-worker/worker.env
sudo chmod 0640 /etc/jassim-unity-worker/worker.env
``

## 4. Preflight and start

Before starting the service, verify:

- `UNITY_EDITOR` exists and can run in batch mode under the `jassim-worker` account.
- The worker startup preflight runs `Unity -version` and requires an exact match with `ProjectSettings/ProjectVersion.txt` (`6000.0.0f1` in the current project).
- `JASSIM_UNITY_PROJECT/Assets` exists.
- `Data/PlaybackEngines/AndroidPlayer` exists beside the Editor installation; the worker refuses to start polling if this module is absent.
- Unity Hub shows a valid license activated for the same host identity that runs the service. The version probe does not activate or transfer a license.
- The API URL is HTTPS and the backend has the matching worker token.

Then run:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now jassim-unity-worker
sudo systemctl status jassim-unity-worker --no-pager
sudo journalctl -u jassim-unity-worker -f
``

The worker polls the authenticated internal queue over outbound HTTPS, claims one job at a time, runs Unity in batch mode, uploads completed APKs to account-scoped storage, and reports the result. The API never runs shell commands or Unity itself.

## Security model

- Worker runs as a dedicated non-root Linux user.
- Token is read only from a root-managed environment file.
- HTTPS is mandatory; no inbound listener is opened.
- Unity is invoked with a fixed argument vector and no shell.
- Job operations are allow-listed by the backend/worker.
- GLB assets are size-limited, SHA-256 verified, and checked as GLB 2.0 before use.
- APK uploads are size-limited and stored in the owning account's job record.
- The systemd unit restricts filesystem writes to the Unity project and artifact directory.
- Rotate the worker token on the backend and host together if it is exposed. Restart the service after rotation.

## Honest deployment status

Files in this directory make the host install repeatable; they do not create a remote machine. A real worker becomes online only after an operator supplies a compatible computer, installs and activates Unity 6 plus Android modules, configures the matching server-side token and HTTPS API URL, and starts the service. Cloud hosting may incur charges and is deliberately not provisioned here.
