import sqlite3
import tempfile
import unittest
from pathlib import Path

from astra_core import AGENT_ROLES, AstraCore, AstraError


class AstraCoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "astra-test.sqlite3"
        self.core = AstraCore(
            connection_factory=lambda: sqlite3.connect(self.db_path, timeout=10),
            backend="sqlite",
        )

    def tearDown(self):
        self.tmp.cleanup()

    def test_four_logical_roles_are_defined(self):
        self.assertEqual(set(AGENT_ROLES), {"planner", "engineer", "reviewer", "researcher"})
        self.assertEqual(len(self.core.list_agents("user-1")["roles"]), 4)

    def test_create_claim_heartbeat_and_complete(self):
        created = self.core.create_task(
            "user-1", "Build scheduler", "Implement durable queue",
            role="engineer", priority=8, payload={"component": "queue"},
        )
        self.assertEqual(created["status"], "queued")
        claim = self.core.claim_task("user-1", "engineer-01", "engineer")
        self.assertIsNotNone(claim)
        self.assertEqual(claim["task"]["id"], created["id"])
        self.assertEqual(claim["task"]["status"], "running")
        self.assertTrue(claim["lease_token"])
        heartbeat = self.core.heartbeat_task(
            "user-1", created["id"], "engineer-01", claim["lease_token"]
        )
        self.assertTrue(heartbeat["ok"])
        completed = self.core.complete_task(
            "user-1", created["id"], "engineer-01", claim["lease_token"],
            {"checks": ["unit-tests"], "passed": True},
        )
        self.assertEqual(completed["status"], "completed")
        self.assertEqual(completed["result"]["passed"], True)
        self.assertIsNone(self.core.claim_task("user-1", "reviewer-01", "reviewer"))
        detail = self.core.get_task("user-1", created["id"], include_events=True)
        self.assertEqual([event["type"] for event in detail["events"]], [
            "created", "claimed", "heartbeat", "completed"
        ])

    def test_lease_token_is_required_and_expiration_is_enforced(self):
        task = self.core.create_task("user-1", "Protected task", role="planner")
        claim = self.core.claim_task("user-1", "planner-01", "planner")
        with self.assertRaises(AstraError) as wrong_token:
            self.core.complete_task("user-1", task["id"], "planner-01", "wrong-token", {})
        self.assertEqual(wrong_token.exception.code, "INVALID_LEASE_TOKEN")

        db = sqlite3.connect(self.db_path)
        try:
            db.execute(
                "UPDATE astra_tasks SET lease_expires_at=0 WHERE id=?",
                (task["id"],),
            )
            db.commit()
        finally:
            db.close()

        with self.assertRaises(AstraError) as expired:
            self.core.heartbeat_task(
                "user-1", task["id"], "planner-01", claim["lease_token"]
            )
        self.assertEqual(expired.exception.code, "INVALID_LEASE_TOKEN")

    def test_two_workers_cannot_claim_the_same_sqlite_task(self):
        from concurrent.futures import ThreadPoolExecutor

        task = self.core.create_task("user-1", "Single claim", role="engineer")
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(
                lambda agent: self.core.claim_task("user-1", agent, "engineer"),
                ["engineer-a", "engineer-b"],
            ))
        claimed = [item for item in results if item is not None]
        self.assertEqual(len(claimed), 1)
        self.assertEqual(claimed[0]["task"]["id"], task["id"])

    def test_tasks_are_isolated_by_owner(self):
        task = self.core.create_task("user-1", "Private task", role="any")
        self.assertIsNone(self.core.get_task("user-2", task["id"]))
        self.assertEqual(self.core.list_tasks("user-2"), [])
        self.assertIsNone(self.core.claim_task("user-2", "planner-02", "planner"))

    def test_failed_task_is_requeued_then_stops_at_attempt_limit(self):
        task = self.core.create_task(
            "user-1", "Retry task", role="researcher", max_attempts=2
        )
        first = self.core.claim_task("user-1", "researcher-01", "researcher")
        result = self.core.fail_task(
            "user-1", task["id"], "researcher-01", first["lease_token"], "temporary"
        )
        self.assertEqual(result["status"], "queued")
        second = self.core.claim_task("user-1", "researcher-01", "researcher")
        result = self.core.fail_task(
            "user-1", task["id"], "researcher-01", second["lease_token"], "permanent"
        )
        self.assertEqual(result["status"], "failed")
        self.assertIsNone(self.core.claim_task("user-1", "researcher-01", "researcher"))

    def test_cancel_task_clears_lease(self):
        task = self.core.create_task("user-1", "Cancel task", role="reviewer")
        claim = self.core.claim_task("user-1", "reviewer-01", "reviewer")
        cancelled = self.core.cancel_task("user-1", task["id"])
        self.assertEqual(cancelled["status"], "cancelled")
        self.assertIsNone(self.core.claim_task("user-1", "reviewer-01", "reviewer"))

    def test_status_counts_are_owner_scoped(self):
        self.core.create_task("user-1", "One", role="any")
        self.core.create_task("user-1", "Two", role="any")
        self.core.create_task("user-2", "Other", role="any")
        status = self.core.status("user-1")
        self.assertEqual(status["task_counts"]["queued"], 2)
        self.assertEqual(status["max_logical_agents"], 4)
        self.assertEqual(self.core.status("user-2")["task_counts"]["queued"], 1)


if __name__ == "__main__":
    unittest.main()
