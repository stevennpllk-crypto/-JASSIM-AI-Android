import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request


def test_service_liveness_and_readiness_without_ollama():
    env = os.environ.copy()
    env.pop("JASSIM_OLLAMA_URL", None)
    env["JASSIM_HOST"] = "127.0.0.1"
    env["JASSIM_PORT"] = "18787"
    process = subprocess.Popen(
        [sys.executable, "-m", "jassim_cloud"],
        cwd=os.path.dirname(os.path.dirname(__file__)),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        deadline = time.time() + 5
        while time.time() < deadline:
            try:
                with urllib.request.urlopen("http://127.0.0.1:18787/health", timeout=0.2) as r:
                    assert r.status == 200
                    assert json.loads(r.read())["status"] == "alive"
                break
            except OSError:
                time.sleep(0.05)
        else:
            raise AssertionError("health endpoint did not start")

        try:
            urllib.request.urlopen("http://127.0.0.1:18787/ready", timeout=1)
        except urllib.error.HTTPError as exc:
            assert exc.code == 503
            assert json.loads(exc.read())["status"] == "not_ready"
        else:
            raise AssertionError("readiness must fail without Ollama")
    finally:
        process.terminate()
        process.wait(timeout=3)
