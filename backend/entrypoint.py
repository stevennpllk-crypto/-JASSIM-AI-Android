#!/usr/bin/env python3
"""Start a private local Ollama runtime when configured, then serve JASSIM unprivileged."""
import json, os, pwd, signal, subprocess, sys, time, urllib.error, urllib.request
from pathlib import Path
from urllib.parse import urlparse

DATA_DIR = Path(os.environ.get("JASSIM_DATA_DIR", "/data")).expanduser()
DATA_DIR.mkdir(parents=True, exist_ok=True)
OLLAMA_URL = os.environ.get("JASSIM_OLLAMA_URL", "http://127.0.0.1:11434").strip()
OLLAMA_MODEL = os.environ.get("JASSIM_OLLAMA_MODEL", "qwen2.5:0.5b").strip()
parsed = urlparse(OLLAMA_URL)
LOCAL_OLLAMA = parsed.scheme == "http" and parsed.hostname in ("127.0.0.1", "localhost", "::1")
JASSIM_PROVIDER = os.environ.get("JASSIM_PROVIDER", "ollama").strip().lower()
ollama_process = None

def stop_ollama(*_args):
    if ollama_process is not None and ollama_process.poll() is None:
        ollama_process.terminate()
        try:
            ollama_process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            ollama_process.kill()
    raise SystemExit(0)

def ollama_json(path, timeout=3):
    request = urllib.request.Request(OLLAMA_URL.rstrip("/") + path)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))

def start_local_ollama():
    global ollama_process
    # Prefer a dedicated Ollama account, but remain compatible with images
    # where the upstream installer did not create it. The app account is
    # already provisioned by the Dockerfile and owns the persistent data path.
    try:
        account = pwd.getpwnam("ollama")
    except KeyError:
        account = pwd.getpwnam("jassim")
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
        user=account.pw_uid,
        group=account.pw_gid,
    )
    ready = False
    for _ in range(90):
        if ollama_process.poll() is not None:
            raise SystemExit("Ollama exited before its API became ready.")
        try:
            ollama_json("/api/tags", timeout=2)
            ready = True
            break
        except (urllib.error.URLError, TimeoutError, ValueError, OSError):
            time.sleep(2)
    if not ready:
        raise SystemExit("Ollama did not become ready within 180 seconds.")
    tags = ollama_json("/api/tags", timeout=5)
    available = {item.get("name", "") for item in tags.get("models", []) if isinstance(item, dict)}
    if not any(name == OLLAMA_MODEL or name.startswith(OLLAMA_MODEL + ":") for name in available):
        print("[JASSIM] Downloading the configured private model: " + OLLAMA_MODEL, flush=True)
        pull = subprocess.run(["ollama", "pull", OLLAMA_MODEL], env=ollama_env, check=False, timeout=900)
        if pull.returncode != 0:
            raise SystemExit("Private Ollama model download failed: " + OLLAMA_MODEL)
    tags = ollama_json("/api/tags", timeout=5)
    names = [item.get("name", "") for item in tags.get("models", []) if isinstance(item, dict)]
    if not any(name == OLLAMA_MODEL or name.startswith(OLLAMA_MODEL + ":") for name in names):
        raise SystemExit("Configured private model is still missing after pull.")
    print("[JASSIM] Private Ollama model is installed: " + OLLAMA_MODEL, flush=True)

if __name__ == "__main__":
    signal.signal(signal.SIGTERM, stop_ollama)
    signal.signal(signal.SIGINT, stop_ollama)
    if LOCAL_OLLAMA and JASSIM_PROVIDER != "openai":
        start_local_ollama()
    else:
        print("[JASSIM] Using configured remote HTTPS Ollama endpoint.", flush=True)
    try:
        os.chown(DATA_DIR, 10001, 10001)
    except PermissionError:
        raise SystemExit("JASSIM_DATA_DIR is not writable by the application user")
    os.setgid(10001)
    os.setuid(10001)
    os.execv(sys.executable, [sys.executable, "/app/server.py"])
