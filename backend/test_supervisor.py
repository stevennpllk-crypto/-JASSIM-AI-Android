import json
import tempfile
import unittest
from pathlib import Path

from supervisor import RecoverySupervisor, write_status


class RecoverySupervisorTests(unittest.TestCase):
    def test_exponential_backoff_is_bounded(self):
        supervisor = RecoverySupervisor(base_delay=2, max_delay=10)
        self.assertEqual(supervisor.record_failure("api", "exit:1"), 2)
        self.assertEqual(supervisor.record_failure("api", "exit:1"), 4)
        self.assertEqual(supervisor.record_failure("api", "exit:1"), 8)
        self.assertEqual(supervisor.record_failure("api", "exit:1"), 10)

    def test_rejects_unknown_component(self):
        supervisor = RecoverySupervisor()
        with self.assertRaises(ValueError):
            supervisor.record_failure("database", "unknown")

    def test_status_is_written_as_valid_json(self):
        supervisor = RecoverySupervisor()
        supervisor.record_failure("ollama", "exit:2")
        supervisor.record_restart("ollama")
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "nested" / "supervisor-status.json"
            write_status(target, supervisor.snapshot())
            payload = json.loads(target.read_text(encoding="utf-8"))
            self.assertEqual(payload["supervisor"], "active")
            self.assertEqual(payload["restarts"]["ollama"], 1)
            self.assertEqual(payload["failures"]["ollama"], 1)


if __name__ == "__main__":
    unittest.main()
