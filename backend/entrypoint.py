#!/usr/bin/env python3
"""Start JASSIM's API immediately while a private local Ollama model initializes."""
import json
import os
import pwd
import signal
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

DATA_DIR = Path(os.environ.get("JASSIM_DATA_DIR", "/data")).expanduser()
DATA_DIR.mkdir(parents=True, exist_ok=True)
OLLAMA_URL = os.environ.get("JASSIM_OLLAMA_URL", "http://127.0.0.1:11434").strip()
OLLAMA_MODEL = os.environ.get("JASSIM_OLLAMA_MODEL", "qwen2.5:0.5b").strip()
parsed = urlparse(OLLAMA_URL)
LOCAL_OLLAMA = parsed.scheme == "http" and parsed.hostname in ("127.0.0.1", "localhost", "::1")

ollama_process = None
ollama_pull_process = None
api_process = None
model_setup_thread = None
shutdown_event = threading.Event()


def drop_to_ollama():
    account = pwd.getpwnam("ollama")
    os.setgroups([])
    os.setgid(account.pw_gid)
    os.setuid(account.pw_uid)


def drop_to_jassim():
    account = pwd.getpwnam("jassim")
    os.setgroups([])
    os.setgid(account.pw_gid)
    os.setuid(account.pw_uid)


def stop_process(process, name):
    if process is None or process.poll() is not None:
        return
    print(f"[JASSIM] Stopping {name}.", flush=True)
    process.terminate()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)


def stop_children(*_args):
    shutdown_event.set()
    stop_process(api_process, "API")
    stop_process(ollama_pull_process, "private model setup")
    stop_process(ollama_process, "private Ollama")
    raise SystemExit(0)


def ollama_json(path, timeout=3):
    request = urllib.request.Request(OLLAMA_URL.rstrip("/") + path)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def model_is_installed(tags):
    available = {
        item.get("name", "")
        for item in tags.get("models", [])
        if isinstance(item, dict)
    }
    return any(name == OLLAMA_MODEL or name.startswith(OLLAMA_MODEL + ":") for name in available)


def ensure_private_model(ollama_env):
    """Wait for Ollama and pull the configured model without blocking the API."""
    global ollama_pull_process
    try:
        ready = False
        for _ in range(90):
            if shutdown_event.is_set():
                return
            if ollama_process is not None and ollama_process.poll() is not None:
                raise RuntimeError("Ollama exited before its API became ready")
            try:
                ollama_json("/api/tags", timeout=2)
                ready = True
                break
            except (urllib.error.URLError, TimeoutError, ValueError, OSError):
                time.sleep(2)

        if not ready:
            raise RuntimeError("Ollama did not become ready within 180 seconds")

        if not model_is_installed(ollama_json("/api/tags", timeout=5)):
            print("[JASSIM] Downloading the configured private model: " + OLLAMA_MODEL, flush=True)
            ollama_pull_process = subprocess.Popen(
                ["ollama", "pull", OLLAMA_MODEL],
                env=ollama_env,
                stdout=sys.stdout,
                stderr=sys.stderr,
                preexec_fn=drop_to_ollama,
            )
            pull_status = ollama_pull_process.wait(timeout=900)
            ollama_pull_process = None
            if pull_status != 0:
                raise RuntimeError("Private Ollama model download failed")

        if not model_is_installed(ollama_json("/api/tags", timeout=5)):
            raise RuntimeError("Configured private model is still missing after pull")

        print("[JASSIM] Private Ollama model is installed: " + OLLAMA_MODEL, flush=True)
    except subprocess.TimeoutExpired:
        stop_process(ollama_pull_process, "timed-out private model setup")
        ollama_pull_process = None
        print("[JASSIM] Private model setup timed out; API remains available but not ready.", flush=True)
    except Exception as exc:
        print("[JASSIM] Private model setup is not ready: " + str(exc), flush=True)


def start_local_ollama():
    """Start Ollama and initialize its model in a daemon thread."""
    global ollama_process, model_setup_thread
    account = pwd.getpwnam("ollama")
    models_dir = Path(os.environ.get("OLLAMA_MODELS", "/data/ollama-models"))
    models_dir.mkdir(parents=True, exist_ok=True)
    os.chown(models_dir, account.pw_uid, account.pw_gid)

    ollama_env = os.environ.copy()
    ollama_env["OLLAMA_HOST"] = "127.0.0.1:11434"
    ollama_env["OLLAMA_MODELS"] = str(models_dir)
    ollama_env["OLLAMA_NUM_PARALLEL"] = "1"
    ollama_env["OLLAMA_MAX_LOADED_MODELS"] = "1"

    print("[JASSIM] Starting private Ollama runtime on loopback.", flush=True)
    ollama_process = subprocess.Popen(
        ["ollama", "serve"],
        env=ollama_env,
        stdout=sys.stdout,
        stderr=sys.stderr,
        preexec_fn=drop_to_ollama,
    )
    model_setup_thread = threading.Thread(
        target=ensure_private_model,
        args=(ollama_env,),
        name="jassim-private-model-setup",
        daemon=True,
    )
    model_setup_thread.start()


def main():
    global api_process
    signal.signal(signal.SIGTERM, stop_children)
    signal.signal(signal.SIGINT, stop_children)

    if LOCAL_OLLAMA:
        try:
            start_local_ollama()
        except Exception as exc:
            # Keep liveness available so the health endpoint can report the real
            # model state instead of making the platform restart-loop the API.
            print("[JASSIM] Could not start local Ollama: " + str(exc), flush=True)
    else:
        print("[JASSIM] Using configured remote HTTPS Ollama endpoint.", flush=True)

    try:
        os.chown(DATA_DIR, 10001, 10001)
    except PermissionError:
        raise SystemExit("JASSIM_DATA_DIR is not writable by the application user")

    print("[JASSIM] Starting private API before model initialization completes.", flush=True)
    api_process = subprocess.Popen(
        [sys.executable, "/app/server.py"],
        env=os.environ.copy(),
        stdout=sys.stdout,
        stderr=sys.stderr,
        preexec_fn=drop_to_jassim,
    )
    try:
        return api_process.wait()
    finally:
        shutdown_event.set()
        stop_process(ollama_pull_process, "private model setup")
        stop_process(ollama_process, "private Ollama")


if __name__ == "__main__":
    raise SystemExit(main())
