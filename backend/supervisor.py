"""Deterministic watchdog primitives for the JASSIM runtime supervisor.

This component never executes model-generated commands. It applies bounded,
observable restart policies to known child processes only.
"""
import json
import os
import tempfile
import time
from pathlib import Path


class RecoverySupervisor:
    def __init__(self, base_delay=2.0, max_delay=60.0):
        self.base_delay = max(0.1, float(base_delay))
        self.max_delay = max(self.base_delay, float(max_delay))
        self.failures = {"api": 0, "ollama": 0}
        self.restarts = {"api": 0, "ollama": 0}
        self.last_failure = {}
        self.last_restart = {}

    def record_failure(self, component, reason):
        if component not in self.failures:
            raise ValueError("unknown_component")
        self.failures[component] += 1
        self.last_failure[component] = {
            "at": time.time(),
            "reason": str(reason)[:160],
        }
        return min(self.max_delay, self.base_delay * (2 ** min(self.failures[component] - 1, 10)))

    def record_restart(self, component):
        if component not in self.restarts:
            raise ValueError("unknown_component")
        self.restarts[component] += 1
        self.last_restart[component] = time.time()

    def snapshot(self):
        return {
            "supervisor": "active",
            "mode": "deterministic_watchdog",
            "failures": dict(self.failures),
            "restarts": dict(self.restarts),
            "last_failure": dict(self.last_failure),
            "last_restart": dict(self.last_restart),
        }


def write_status(path, payload):
    """Atomically publish a small status document for diagnostics."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=target.name + ".", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, ensure_ascii=False, separators=(",", ":"))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
    finally:
        try:
            if os.path.exists(temporary):
                os.unlink(temporary)
        except OSError:
            pass
