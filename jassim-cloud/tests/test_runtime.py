import json
import os
import socket
import subprocess
import sys
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path


class RuntimeProcessTests(unittest.TestCase):
    def test_liveness_and_readiness_without_ollama(self):
        project_dir = Path(__file__).resolve().parents[1]
        env = os.environ.copy()
        env.pop("JASSIM_OLLAMA_URL", None)
        env["JASSIM_HOST"] = "127.0.0.1"

        # Ask the OS for an available port, then release it before starting the child.
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        env["JASSIM_PORT"] = str(port)
        base_url = f"http://127.0.0.1:{port}"

        process = subprocess.Popen(
            [sys.executable, "-m", "jassim_cloud"],
            cwd=project_dir,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            deadline = time.monotonic() + 8
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    stderr = process.stderr.read() if process.stderr else ""
                    self.fail(f"service exited during startup: {stderr}")
                try:
                    with urllib.request.urlopen(base_url + "/health", timeout=0.3) as response:
                        payload = json.loads(response.read())
                        self.assertEqual(response.status, 200)
                        self.assertEqual(payload["status"], "alive")
                    break
                except (OSError, urllib.error.URLError):
                    time.sleep(0.05)
            else:
                self.fail("health endpoint did not start within 8 seconds")

            with self.assertRaises(urllib.error.HTTPError) as raised:
                urllib.request.urlopen(base_url + "/ready", timeout=1)
            self.assertEqual(raised.exception.code, 503)
            payload = json.loads(raised.exception.read())
            self.assertEqual(payload["status"], "not_ready")
            self.assertFalse(payload["runtime"]["configured"])
        finally:
            process.terminate()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=3)
            if process.stderr:
                process.stderr.close()


if __name__ == "__main__":
    unittest.main()
