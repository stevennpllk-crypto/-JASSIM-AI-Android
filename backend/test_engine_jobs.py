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

    def test_worker_claims_job_once_and_completes_it(self):
        created = engine_jobs.create_job(self.db, "user-a", {
            "project_id": "demo", "operation": "build.android", "payload": {"target": "android"}
        })
        claimed = engine_jobs.claim_next_job(self.db)
        self.assertEqual(claimed["job_id"], created["job_id"])
        self.assertEqual(claimed["status"], "running")
        self.assertIsNone(engine_jobs.claim_next_job(self.db))
        self.assertTrue(engine_jobs.finish_job(
            self.db, created["job_id"], True, "Build complete.", "https://artifacts.example/app.apk"
        ))
        job = engine_jobs.get_job(self.db, "user-a", created["job_id"])
        self.assertEqual(job["status"], "succeeded")
        self.assertEqual(job["progress"], 100)

    def test_stale_worker_lease_requeues_abandoned_job(self):
        created = engine_jobs.create_job(self.db, "user-a", {
            "project_id": "demo", "operation": "project.create", "payload": {}
        })
        engine_jobs.claim_next_job(self.db)
        self.db.execute(
            "UPDATE engine_jobs SET updated_at=? WHERE job_id=?",
            ("2000-01-01T00:00:00+00:00", created["job_id"])
        )
        self.db.commit()
        self.assertEqual(engine_jobs.recover_stale_jobs(self.db), 1)
        queued = engine_jobs.get_job(self.db, "user-a", created["job_id"])
        self.assertEqual(queued["status"], "queued")
        self.assertEqual(queued["progress"], 0)
        self.assertIn("lease expired", queued["message"])
        reclaimed = engine_jobs.claim_next_job(self.db)
        self.assertEqual(reclaimed["job_id"], created["job_id"])
        self.assertEqual(reclaimed["status"], "running")

    def test_android_artifact_is_stored_with_integrity_and_account_scope(self):
        created = engine_jobs.create_job(self.db, "user-a", {
            "project_id": "demo", "operation": "build.android", "payload": {}
        })
        engine_jobs.claim_next_job(self.db)
        apk = b"PK\x03\x04" + b"sample-apk-content"
        stored = engine_jobs.store_artifact(self.db, created["job_id"], apk)
        self.assertEqual(stored["size_bytes"], len(apk))
        self.assertEqual(len(stored["sha256"]), 64)
        self.assertIsNone(engine_jobs.get_artifact(self.db, "user-b", created["job_id"]))
        self.assertIsNone(engine_jobs.get_artifact(self.db, "user-a", created["job_id"]))
        self.assertTrue(engine_jobs.finish_job(self.db, created["job_id"], True, "built"))
        fetched = engine_jobs.get_artifact(self.db, "user-a", created["job_id"])
        self.assertEqual(fetched["content"], apk)
        self.assertEqual(fetched["sha256"], stored["sha256"])

    def test_artifact_rejects_non_zip_and_unclaimed_jobs(self):
        created = engine_jobs.create_job(self.db, "user-a", {
            "project_id": "demo", "operation": "build.android", "payload": {}
        })
        with self.assertRaisesRegex(ValueError, "artifact_not_a_zip_package"):
            engine_jobs.store_artifact(self.db, created["job_id"], b"not-an-apk")
        with self.assertRaisesRegex(ValueError, "build_job_not_running"):
            engine_jobs.store_artifact(self.db, "a" * 24, b"PK\x03\x04" + b"test")

    def test_worker_rejects_non_https_artifact(self):
        created = engine_jobs.create_job(self.db, "user-a", {
            "project_id": "demo", "operation": "project.create", "payload": {}
        })
        engine_jobs.claim_next_job(self.db)
        with self.assertRaisesRegex(ValueError, "artifact_url_must_be_https"):
            engine_jobs.finish_job(self.db, created["job_id"], True, "done", "http://bad.example/file")

    def test_worker_cannot_complete_unclaimed_or_completed_job(self):
        created = engine_jobs.create_job(self.db, "user-a", {
            "project_id": "demo", "operation": "project.create", "payload": {}
        })
        self.assertFalse(engine_jobs.finish_job(self.db, created["job_id"], True))
        engine_jobs.claim_next_job(self.db)
        self.assertTrue(engine_jobs.finish_job(self.db, created["job_id"], False, "worker unavailable"))
        self.assertFalse(engine_jobs.finish_job(self.db, created["job_id"], True))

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
