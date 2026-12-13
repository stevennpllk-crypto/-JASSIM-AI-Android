import json
import sqlite3
import unittest

import engine_jobs


class EngineJobQueueTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        engine_jobs.ensure_schema(self.db)

    def tearDown(self):
        self.db.close()

    def test_create_and_read_job(self):
        job = engine_jobs.create_job(self.db, "user-a", {
            "project_id": "space_game", "operation": "build.android",
            "payload": {"scene": "Main", "target": "android"}
        })
        self.assertEqual(job["status"], "queued")
        self.assertEqual(job["progress"], 0)
        self.assertEqual(job["payload"]["target"], "android")
        self.assertEqual(engine_jobs.get_job(self.db, "user-a", job["job_id"])["job_id"], job["job_id"])

    def test_jobs_are_account_scoped(self):
        job = engine_jobs.create_job(self.db, "user-a", {
            "project_id": "demo", "operation": "project.create", "payload": {}
        })
        self.assertIsNone(engine_jobs.get_job(self.db, "user-b", job["job_id"]))
        self.assertEqual(engine_jobs.list_jobs(self.db, "user-b"), [])

    def test_rejects_unsupported_operation_and_unknown_fields(self):
        with self.assertRaisesRegex(ValueError, "unsupported_engine_operation"):
            engine_jobs.create_job(self.db, "user-a", {
                "project_id": "demo", "operation": "shell.exec", "payload": {}
            })
        with self.assertRaisesRegex(ValueError, "unknown_engine_job_fields"):
            engine_jobs.create_job(self.db, "user-a", {
                "project_id": "demo", "operation": "project.create",
                "payload": {}, "user_id": "user-b"
            })

    def test_rejects_invalid_project_and_oversized_payload(self):
        with self.assertRaisesRegex(ValueError, "invalid_project_id"):
            engine_jobs.create_job(self.db, "user-a", {
                "project_id": "../escape", "operation": "project.create", "payload": {}
            })
        with self.assertRaisesRegex(ValueError, "engine_payload_too_large"):
            engine_jobs.create_job(self.db, "user-a", {
                "project_id": "demo", "operation": "scene.generate",
                "payload": {"prompt": "x" * (engine_jobs.MAX_PAYLOAD_CHARS + 1)}
            })

    def test_queue_limit_is_enforced(self):
        original = engine_jobs.MAX_JOBS_PER_ACCOUNT
        engine_jobs.MAX_JOBS_PER_ACCOUNT = 1
        try:
            engine_jobs.create_job(self.db, "user-a", {
                "project_id": "demo", "operation": "project.create", "payload": {}
            })
            with self.assertRaisesRegex(ValueError, "engine_job_limit_reached"):
                engine_jobs.create_job(self.db, "user-a", {
                    "project_id": "demo", "operation": "project.create", "payload": {}
                })
        finally:
            engine_jobs.MAX_JOBS_PER_ACCOUNT = original


if __name__ == "__main__":
    unittest.main()
