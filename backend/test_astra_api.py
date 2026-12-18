import io
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from urllib.parse import urlparse
from unittest.mock import patch

import server
from astra_core import AstraCore


class AstraApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        db_path = Path(self.temp.name) / "astra-api.sqlite3"
        self.core = AstraCore(
            connection_factory=lambda: sqlite3.connect(db_path, timeout=10),
            backend="sqlite",
        )
        self.previous_core = server.ASTRA_CORE
        server.ASTRA_CORE = self.core

    def tearDown(self):
        server.ASTRA_CORE = self.previous_core
        self.temp.cleanup()

    def make_handler(self, identity=None, body=None):
        raw = json.dumps(body or {}).encode("utf-8")
        handler = server.Handler.__new__(server.Handler)
        handler.headers = {"Content-Length": str(len(raw))}
        handler.rfile = io.BytesIO(raw)
        handler.request_id = "test-request"
        handler.path = "/api/astra/tasks"
        handler.response = None
        handler.current_identity = lambda: identity
        handler.astra_rate_limited = lambda _identity: False
        handler.send_json = lambda status, payload: setattr(
            handler, "response", (status, payload)
        )
        return handler

    def test_authenticated_user_can_create_and_list_own_task(self):
        identity = {"user_id": "user-1", "email": "user-1@example.test"}
        handler = self.make_handler(identity, {
            "title": "Review Android build",
            "description": "Inspect the generated build report.",
            "role": "reviewer",
            "priority": 7,
            "payload": {"project": "JASSIM"},
        })

        handler.handle_astra_post("/api/astra/tasks")
        self.assertEqual(handler.response[0], 201)
        task_id = handler.response[1]["task"]["id"]
        self.assertEqual(handler.response[1]["task"]["status"], "queued")

        list_handler = self.make_handler(identity)
        list_handler.handle_astra_get(urlparse("/api/astra/tasks"))
        self.assertEqual(list_handler.response[0], 200)
        self.assertEqual(
            [task["id"] for task in list_handler.response[1]["tasks"]],
            [task_id],
        )

    def test_task_details_are_scoped_to_the_authenticated_user(self):
        created = self.core.create_task(
            "user-1", "Private task", "Only owner may read this task.",
            role="planner",
        )
        handler = self.make_handler({"user_id": "user-2"})
        handler.handle_astra_get(urlparse("/api/astra/tasks/" + created["id"]))
        self.assertEqual(handler.response[0], 404)
        self.assertEqual(handler.response[1]["error"], "task_not_found")

    def test_task_api_rejects_missing_identity(self):
        handler = self.make_handler(None)
        handler.handle_astra_post("/api/astra/tasks")
        self.assertEqual(handler.response[0], 401)
        self.assertEqual(handler.response[1]["error"], "unauthorized")

    def test_task_api_enforces_request_size_limit(self):
        identity = {"user_id": "user-1"}
        handler = self.make_handler(identity, {"title": "x"})
        handler.headers = {"Content-Length": "65537"}
        handler.handle_astra_post("/api/astra/tasks")
        self.assertEqual(handler.response[0], 413)
        self.assertEqual(handler.response[1]["error"], "invalid_body_size")


if __name__ == "__main__":
    unittest.main()
