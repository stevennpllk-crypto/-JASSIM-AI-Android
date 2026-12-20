"""Minimal health/readiness API; standard library only."""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from . import __version__


def ollama_status() -> dict[str, Any]:
    base = os.environ.get("JASSIM_OLLAMA_URL", "").strip().rstrip("/")
    if not base:
        return {"configured": False, "reachable": False, "model_runtime": "ollama"}
    request = urllib.request.Request(
        base + "/api/tags",
        headers={"Accept": "application/json"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=2.5) as response:
            payload = json.loads(response.read(1_000_000).decode("utf-8"))
            models = payload.get("models", []) if isinstance(payload, dict) else []
            return {
                "configured": True,
                "reachable": response.status == 200,
                "model_runtime": "ollama",
                "available_model_count": len(models) if isinstance(models, list) else 0,
            }
    except (OSError, ValueError, urllib.error.URLError):
        return {
            "configured": True,
            "reachable": False,
            "model_runtime": "ollama",
        }


class Handler(BaseHTTPRequestHandler):
    server_version = "JASSIMCloudCore/0.1"

    def _send(self, status: int, body: dict[str, Any]) -> None:
        encoded = json.dumps(body, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(encoded)

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/health":
            self._send(200, {"status": "alive", "service": "jassim-cloud-core", "version": __version__})
            return
        if self.path == "/ready":
            runtime = ollama_status()
            ready = bool(runtime["reachable"])
            self._send(200 if ready else 503, {
                "status": "ready" if ready else "not_ready",
                "service": "jassim-cloud-core",
                "runtime": runtime,
            })
            return
        if self.path == "/v1/status":
            runtime = ollama_status()
            self._send(200, {
                "service": "jassim-cloud-core",
                "version": __version__,
                "runtime": runtime,
                "inference_api_enabled": False,
                "production_deployment": False,
            })
            return
        self._send(404, {"error": "not_found"})

    def log_message(self, fmt: str, *args: object) -> None:
        # Keep access logs useful without dumping headers or environment values.
        super().log_message(fmt, *args)


def main() -> None:
    host = os.environ.get("JASSIM_HOST", "127.0.0.1")
    port = int(os.environ.get("JASSIM_PORT", "8787"))
    if not 1 <= port <= 65535:
        raise SystemExit("JASSIM_PORT must be between 1 and 65535")
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"JASSIM Cloud Core {__version__} listening on {host}:{port}", flush=True)
    try:
        server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
