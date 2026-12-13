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

from worker.unity_preflight import validate_android_support

API_URL = os.environ.get("JASSIM_API_URL", "").rstrip("/")
WORKER_TOKEN = os.environ.get("JASSIM_WORKER_TOKEN", "")
UNITY_EDITOR = os.environ.get("UNITY_EDITOR", "")
UNITY_PROJECT = Path(os.environ.get("JASSIM_UNITY_PROJECT", "")).expanduser().resolve()
POLL_SECONDS = max(2, min(int(os.environ.get("JASSIM_WORKER_POLL_SECONDS", "5")), 60))
ARTIFACT_DIR = Path(os.environ.get("JASSIM_ARTIFACT_DIR", "./artifacts")).resolve()
MAX_JOB_SECONDS = max(60, min(int(os.environ.get("JASSIM_UNITY_TIMEOUT_SECONDS", "1800")), 7200))


class WorkerError(RuntimeError):
    pass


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


def run_job(job):
    if not isinstance(job, dict):
        raise WorkerError("invalid_job_envelope")
    job_id = job.get("job_id")
    operation = job.get("operation")
    allowed = {"project.create", "scene.generate", "project.validate", "build.android"}
    if operation not in allowed:
        raise WorkerError("unsupported_operation")
    if not isinstance(job_id, str) or len(job_id) != 24:
        raise WorkerError("invalid_job_id")

    if operation == "build.android":
        try:
            module_path = validate_android_support(UNITY_EDITOR)
        except RuntimeError as exc:
            raise WorkerError(str(exc)) from exc
        print("JASSIM_ANDROID_BUILD_SUPPORT:", module_path)

    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    output_apk = ARTIFACT_DIR / (job_id + ".apk")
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
        if not output_apk.is_file() or output_apk.stat().st_size < 10240:
            raise WorkerError("Unity reported success but the Android APK is missing or invalid")
        # A local path is deliberately not exposed as a public artifact URL.
        return "Android APK built locally: " + output_apk.name
    return "Unity operation completed: " + operation


def main():
    try:
        validate_config()
    except WorkerError as exc:
        print("JASSIM_WORKER_CONFIG_ERROR:", exc, file=sys.stderr)
        return 2

    print("JASSIM Unity worker online; project:", UNITY_PROJECT)
    while True:
        try:
            result = request_json("/internal/engine/jobs/claim", {})
            job = result.get("job")
            if not job:
                time.sleep(POLL_SECONDS)
                continue
            job_id = job.get("job_id", "")
            try:
                message = run_job(job)
                outcome = {"success": True, "message": message, "artifact_url": ""}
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
