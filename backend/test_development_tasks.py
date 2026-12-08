import sqlite3
import unittest

import development_tasks


class DevelopmentTaskLedgerTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.execute(
            """CREATE TABLE development_tasks (
                task_id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                title TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL,
                evidence TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )"""
        )

    def tearDown(self):
        self.db.close()

    def test_tasks_are_persisted_and_scoped_to_the_account(self):
        created = development_tasks.create_task(
            self.db, "user-a",
            {"title": "اختبار واجهة النظام", "description": "اختبار الأقسام"},
        )
        self.assertEqual(created["status"], "todo")
        self.assertTrue(created["task_id"])
        self.assertEqual(len(development_tasks.list_tasks(self.db, "user-a")), 1)
        self.assertEqual(development_tasks.list_tasks(self.db, "user-b"), [])
        self.assertIsNone(development_tasks.get_task(self.db, "user-b", created["task_id"]))

    def test_status_and_evidence_can_be_updated(self):
        created = development_tasks.create_task(self.db, "user-a", {"title": "مهمة"})
        updated = development_tasks.update_task(
            self.db, "user-a", created["task_id"],
            {"status": "blocked", "evidence": "بانتظار اتصال الخادم"},
        )
        self.assertEqual(updated["status"], "blocked")
        self.assertEqual(updated["evidence"], "بانتظار اتصال الخادم")
        self.assertGreaterEqual(updated["updated_at"], created["created_at"])

    def test_update_does_not_allow_another_account_to_modify_task(self):
        created = development_tasks.create_task(self.db, "user-a", {"title": "مهمة"})
        self.assertIsNone(development_tasks.update_task(
            self.db, "user-b", created["task_id"], {"status": "done"}
        ))
        self.assertEqual(development_tasks.get_task(self.db, "user-a", created["task_id"])["status"], "todo")

    def test_invalid_status_and_oversized_fields_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "invalid_task_status"):
            development_tasks.create_task(self.db, "user-a", {"title": "مهمة", "status": "unknown"})
        with self.assertRaisesRegex(ValueError, "title_too_long"):
            development_tasks.create_task(self.db, "user-a", {"title": "x" * 161})

    def test_unknown_fields_and_empty_titles_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "unknown_task_fields"):
            development_tasks.create_task(self.db, "user-a", {"title": "مهمة", "user_id": "attacker"})
        with self.assertRaisesRegex(ValueError, "title_required"):
            development_tasks.create_task(self.db, "user-a", {"title": "   "})

    def test_account_task_limit_is_enforced(self):
        development_tasks.create_task(self.db, "user-a", {"title": "الأولى"}, max_tasks=1)
        with self.assertRaisesRegex(ValueError, "task_limit_reached"):
            development_tasks.create_task(self.db, "user-a", {"title": "الثانية"}, max_tasks=1)


if __name__ == "__main__":
    unittest.main()
