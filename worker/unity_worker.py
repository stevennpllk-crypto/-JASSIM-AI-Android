#!/usr/bin/env python3
"""Trusted, single-job-at-a-time Unity Editor worker for JASSIM.

Run this only on a machine where Unity 6 and Android Build Support are installed.
The worker token belongs in the machine's environment, never in the Android app.
"""
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from worker.unity_apk import UnityApkValidationError, validate_unity_android_apk
from worker.unity_preflight import validate_android_support, validate_unity_android_installation

API_URL = os.environ.get("JASSIM_API_URL", "").rstrip("/")
WORKER_TOKEN = os.environ.get("JASSIM_WORKER_TOKEN", "")
UNITY_EDITOR = os.environ.get("UNITY_EDITOR", "")
UNITY_PROJECT = Path(os.environ.get("JASSIM_UNITY_PROJECT", "")).expanduser().resolve()
POLL_SECONDS = max(2, min(int(os.environ.get("JASSIM_WORKER_POLL_SECONDS", "5")), 60))
ARTIFACT_DIR = Path(os.environ.get("JASSIM_ARTIFACT_DIR", "./artifacts")).resolve()
MAX_JOB_SECONDS = max(60, min(int(os.environ.get("JASSIM_UNITY_TIMEOUT_SECONDS", "1800")), 7200))


class WorkerError(RuntimeError):
    pass

def is_valid_job_id(value):
    """Return whether an opaque backend job ID is safe for paths and API routes."""
    import re
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_-]{24}", value) is not None


def validate_config():
    if not API_URL.startswith("https://"):
        raise WorkerError("JASSIM_API_URL must be HTTPS")
    if not WORKER_TOKEN:
        raise WorkerError("JASSIM_WORKER_TOKEN is required")
    if not UNITY_EDITOR or not Path(UNITY_EDITOR).is_file():
        raise WorkerError("UNITY_EDITOR must point to an installed Unity Editor executable")
    if not (UNITY_PROJECT / "ProjectSettings" / "ProjectVersion.txt").is_file():
        raise WorkerError("JASSIM_UNITY_PROJECT is not a Unity project")
    if not (UNITY_PROJECT / "Assets").is_dir():
        raise WorkerError("Unity project Assets directory is missing")


def request_json(path, body):
    data = json.dumps(body, separators=(",", ":")).encode("utf-8")
    request = urllib.request.Request(
        API_URL + path,
        data=data,
        headers={"Authorization": "Bearer " + WORKER_TOKEN,
                 "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read(512).decode("utf-8", "replace")
        raise WorkerError(f"Worker API returned HTTP {exc.code}: {detail}") from exc


def download_glb_asset(user_id, project_id, asset_id, expected_sha256=""):
    """Fetch one account-scoped GLB through the trusted worker endpoint and verify it."""
    import hashlib
    import re
    import struct
    from urllib.parse import quote

    for value, pattern, label in (
        (user_id, r"[A-Za-z0-9_-]{1,200}", "user_id"),
        (project_id, r"[A-Za-z0-9_-]{1,64}", "project_id"),
        (asset_id, r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", "asset_id"),
    ):
        if not isinstance(value, str) or not re.fullmatch(pattern, value):
            raise WorkerError("invalid_" + label)
    if expected_sha256 and not re.fullmatch(r"[0-9a-fA-F]{64}", expected_sha256):
        raise WorkerError("invalid_asset_sha256")

    cache_root = (ARTIFACT_DIR / ".glb-cache").resolve()
    target_dir = (cache_root / user_id / project_id).resolve()
    if cache_root not in target_dir.parents:
        raise WorkerError("invalid_asset_cache_path")
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / (asset_id + ".glb")

    url = (API_URL + "/internal/engine/assets/" + quote(project_id, safe="") +
           "/" + quote(asset_id, safe="") + "/content?user_id=" + quote(user_id, safe=""))
    request = urllib.request.Request(url, headers={"Authorization": "Bearer " + WORKER_TOKEN})
    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            raw = response.read(100 * 1024 * 1024 + 1)
            header_digest = response.headers.get("X-Asset-SHA256", "")
    except urllib.error.HTTPError as exc:
        raise WorkerError("asset_download_http_" + str(exc.code)) from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise WorkerError("asset_download_failed: " + str(exc)[:160]) from exc

    if not 20 <= len(raw) <= 100 * 1024 * 1024:
        raise WorkerError("asset_size_out_of_range")
    digest = hashlib.sha256(raw).hexdigest()
    if not re.fullmatch(r"[0-9a-fA-F]{64}", header_digest) or digest.lower() != header_digest.lower():
        raise WorkerError("asset_server_digest_mismatch")
    if expected_sha256 and digest.lower() != expected_sha256.lower():
        raise WorkerError("asset_expected_digest_mismatch")
    magic, version, declared_length = struct.unpack("<III", raw[:12])
    if magic != 0x46546C67 or version != 2 or declared_length != len(raw):
        raise WorkerError("asset_is_not_valid_glb_2")
    temporary = target.with_suffix(".glb.tmp")
    temporary.write_bytes(raw)
    temporary.replace(target)
    return target


def prepare_job_assets(job):
    """Verify GLBs and package them inside Unity StreamingAssets for the final player."""
    import copy
    import hashlib
    import re
    import shutil

    prepared = copy.deepcopy(job)
    payload = prepared.get("payload")
    if not isinstance(payload, dict):
        return prepared
    models = payload.get("models", [])
    if not isinstance(models, list):
        raise WorkerError("invalid_models_payload")

    for model in models:
        if not isinstance(model, dict) or not model.get("asset_id"):
            continue
        user_id = prepared.get("user_id", "")
        project_id = prepared.get("project_id", "")
        asset_id = model["asset_id"]
        if not isinstance(asset_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", asset_id):
            raise WorkerError("invalid_asset_id")
        local_path = download_glb_asset(
            user_id, project_id, asset_id, model.get("sha256", "")
        )

        # Isolate account/project assets without exposing user IDs in Unity paths.
        scope = hashlib.sha256((str(user_id) + "/" + str(project_id)).encode("utf-8")).hexdigest()[:24]
        relative = Path("JASSIMModels") / scope / (asset_id + ".glb")
        streaming_root = (UNITY_PROJECT / "Assets" / "StreamingAssets").resolve()
        target = (streaming_root / relative).resolve()
        if streaming_root not in target.parents:
            raise WorkerError("invalid_streaming_asset_path")
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_suffix(".glb.tmp")
        shutil.copyfile(local_path, temporary)
        temporary.replace(target)

        model.pop("asset_id", None)
        model.pop("sha256", None)
        model["uri"] = "streamingassets://" + relative.as_posix()
    return prepared


def upload_android_artifact(job_id, apk_path):
    """Upload a verified Unity Player APK to private account-scoped storage."""
    if not apk_path.is_file():
        raise WorkerError("android_apk_missing")
    size = apk_path.stat().st_size
    if size < 10240 or size > 200 * 1024 * 1024:
        raise WorkerError("android_apk_size_out_of_range")
    data = apk_path.read_bytes()
    request = urllib.request.Request(
        API_URL + "/internal/engine/jobs/" + job_id + "/artifact",
        data=data,
        headers={"Authorization": "Bearer " + WORKER_TOKEN,
                 "Content-Type": "application/vnd.android.package-archive"},
        method="PUT",
    )
    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read(512).decode("utf-8", "replace")
        raise WorkerError("artifact_upload_http_" + str(exc.code) + ": " + detail) from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise WorkerError("artifact_upload_failed: " + str(exc)[:160]) from exc
    artifact = result.get("artifact", {}) if isinstance(result, dict) else {}
    if result.get("stored") is not True or artifact.get("size_bytes") != size:
        raise WorkerError("artifact_upload_not_confirmed")
    return API_URL + "/api/engine/jobs/" + job_id + "/artifact"


def run_job(job):
    if not isinstance(job, dict):
        raise WorkerError("invalid_job_envelope")
    job_id = job.get("job_id")
    operation = job.get("operation")
    allowed = {"project.create", "scene.generate", "project.validate", "build.android"}
    if operation not in allowed:
        raise WorkerError("unsupported_operation")
    # Job IDs become local artifact filenames and API path segments. Enforce
    # the backend's opaque 24-character identifier alphabet before either use.
    if not is_valid_job_id(job_id):
        raise WorkerError("invalid_job_id")

    if operation in {"project.create", "scene.generate", "build.android"}:
        project_id = job.get("project_id")
        import re
        if not isinstance(project_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", project_id):
            raise WorkerError("invalid_project_id")

    if operation == "build.android":
        try:
            module_path = validate_android_support(UNITY_EDITOR)
        except RuntimeError as exc:
            raise WorkerError(str(exc)) from exc
        print("JASSIM_ANDROID_BUILD_SUPPORT:", module_path)

    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    output_apk = ARTIFACT_DIR / (job_id + ".apk")
    # A retried job may reuse its opaque ID. Never let a previous APK satisfy
    # the current build attempt if Unity exits without producing a fresh file.
    if output_apk.is_symlink() or output_apk.exists():
        if output_apk.is_symlink() or not output_apk.is_file():
            raise WorkerError("android_apk_output_path_is_not_a_regular_file")
        output_apk.unlink()
    job = prepare_job_assets(job)
    env = os.environ.copy()
    env["JASSIM_ENGINE_JOB_JSON"] = json.dumps(job, separators=(",", ":"))
    env["JASSIM_ENGINE_OUTPUT_APK"] = str(output_apk)

    args = [
        UNITY_EDITOR,
        "-batchmode", "-nographics", "-quit",
        "-projectPath", str(UNITY_PROJECT),
        "-executeMethod", "Jassim.Editor.EngineJobEntrypoint.Run",
        "-logFile", "-",
    ]
    completed = subprocess.run(
        args, env=env, cwd=str(UNITY_PROJECT),
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, timeout=MAX_JOB_SECONDS, check=False,
    )
    log_tail = (completed.stdout or "")[-3000:]
    if completed.returncode != 0:
        raise WorkerError("Unity Editor failed (exit " + str(completed.returncode) + "): " + log_tail[-900:])
    if operation == "build.android":
        if not output_apk.is_file():
            raise WorkerError("Unity reported success but the Android APK is missing")
        try:
            validation = validate_unity_android_apk(output_apk)
        except UnityApkValidationError as exc:
            raise WorkerError("Unity Android Player validation failed: " + str(exc)) from exc
        print(
            "JASSIM_UNITY_PLAYER_APK_VALIDATED:",
            validation["unity_libraries"],
            "| data:",
            validation["unity_data_marker"],
        )
        artifact_url = upload_android_artifact(job_id, output_apk)
        return "Unity Android Player APK built and stored (" + str(validation["size_bytes"]) + " bytes). Download: " + artifact_url
    return "Unity operation completed: " + operation


def main():
    try:
        validate_config()
    except WorkerError as exc:
        print("JASSIM_WORKER_CONFIG_ERROR:", exc, file=sys.stderr)
        return 2

    try:
        installation = validate_unity_android_installation(UNITY_EDITOR, UNITY_PROJECT)
    except RuntimeError as exc:
        print("JASSIM_WORKER_PREFLIGHT_ERROR:", exc, file=sys.stderr)
        return 3

    print(
        "JASSIM Unity worker online; project:", UNITY_PROJECT,
        "| Unity:", installation["unity_version"],
        "| Android Build Support:", installation["android_module"],
    )
    while True:
        try:
            result = request_json("/internal/engine/jobs/claim", {})
            job = result.get("job")
            if not job:
                time.sleep(POLL_SECONDS)
                continue
            job_id = job.get("job_id", "")
            # Never interpolate an untrusted claimed ID into the completion URL.
            # Invalid envelopes cannot be safely acknowledged through this route.
            if not is_valid_job_id(job_id):
                print("JASSIM worker rejected claimed job with invalid ID", file=sys.stderr)
                time.sleep(POLL_SECONDS)
                continue
            try:
                message = run_job(job)
                artifact_url = API_URL + "/api/engine/jobs/" + job_id + "/artifact" if message.startswith("Unity Android Player APK built and stored ") else ""
                outcome = {"success": True, "message": message, "artifact_url": artifact_url}
            except (WorkerError, subprocess.TimeoutExpired, OSError) as exc:
                outcome = {"success": False, "message": str(exc)[:950], "artifact_url": ""}
            completion = request_json("/internal/engine/jobs/" + job_id + "/complete", outcome)
            if not isinstance(completion, dict) or completion.get("job", {}).get("updated") is not True:
                raise WorkerError("job_completion_was_not_accepted")
            print("JASSIM job", job_id, "=>", "succeeded" if outcome["success"] else "failed")
        except KeyboardInterrupt:
            print("JASSIM worker stopping")
            return 0
        except Exception as exc:
            print("JASSIM worker transient error:", str(exc)[:300], file=sys.stderr)
            time.sleep(min(POLL_SECONDS * 2, 60))


if __name__ == "__main__":
    raise SystemExit(main())
