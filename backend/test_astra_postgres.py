"""PostgreSQL integration coverage for Astra's distributed task broker.

The tests are skipped unless ASTRA_TEST_DATABASE_URL is configured. CI supplies
an isolated PostgreSQL service so SKIP LOCKED behavior is exercised for real.
"""
from __future__ import annotations

import os
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor

try:
    import psycopg
except ImportError:  # pragma: no cover - exercised only in PostgreSQL CI
    psycopg = None

from astra_core import AstraCore
import storage


DATABASE_URL = os.environ.get("ASTRA_TEST_DATABASE_URL", "").strip()


@unittest.skipUnless(DATABASE_URL and psycopg, "PostgreSQL integration database is not configured")
class AstraPostgresTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.core = AstraCore(
            connection_factory=lambda: storage.PostgresConnection(psycopg.connect(DATABASE_URL, connect_timeout=10)),
            backend="postgresql",
        )
        cls.owner = "pg-test-" + uuid.uuid4().hex
        # Initialize the schema before tests run concurrently.
        cls.core.status(cls.owner)

    @classmethod
    def tearDownClass(cls):
        with psycopg.connect(DATABASE_URL, connect_timeout=10) as db:
            db.execute("DELETE FROM astra_task_events WHERE owner_id=%s", (cls.owner,))
            db.execute("DELETE FROM astra_tasks WHERE owner_id=%s", (cls.owner,))
            db.execute("DELETE FROM astra_agents WHERE owner_id=%s", (cls.owner,))

    def test_postgres_claim_is_exclusive_across_workers(self):
        task = self.core.create_task(
            self.owner, "Exclusive PostgreSQL claim", role="engineer"
        )
        workers = ["pg-engineer-a", "pg-engineer-b"]
        with ThreadPoolExecutor(max_workers=2) as pool:
            claims = list(pool.map(
                lambda agent: self.core.claim_task(self.owner, agent, "engineer"),
                workers,
            ))
        successful = [claim for claim in claims if claim is not None]
        self.assertEqual(len(successful), 1)
        self.assertEqual(successful[0]["task"]["id"], task["id"])

    def test_postgres_lease_lifecycle_and_owner_isolation(self):
        task = self.core.create_task(
            self.owner, "PostgreSQL lease lifecycle", role="reviewer"
        )
        claim = self.core.claim_task(self.owner, "pg-reviewer", "reviewer")
        self.assertIsNotNone(claim)
        self.assertTrue(self.core.heartbeat_task(
            self.owner, task["id"], "pg-reviewer", claim["lease_token"]
        )["ok"])
        completed = self.core.complete_task(
            self.owner, task["id"], "pg-reviewer", claim["lease_token"],
            {"passed": True},
        )
        self.assertEqual(completed["status"], "completed")
        self.assertIsNone(self.core.get_task("different-owner", task["id"]))


if __name__ == "__main__":
    unittest.main()
