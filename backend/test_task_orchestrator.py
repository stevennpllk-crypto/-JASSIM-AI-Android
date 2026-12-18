import unittest

import task_orchestrator


class TaskOrchestratorTests(unittest.TestCase):
    def valid_plan(self):
        return {
            "goal": "إنشاء تطبيق تجريبي",
            "summary": "خطة قابلة للتحقق",
            "steps": [{
                "id": "s1",
                "title": "إنشاء الهيكل",
                "description": "إعداد ملفات المشروع",
                "agent": "coding",
                "tool": "none",
                "risk": "low",
                "approval": "automatic",
                "acceptance_criteria": ["وجود ملف الدخول"]
            }],
            "requires_user_input": False,
            "questions": []
        }

    def test_valid_plan_is_normalized(self):
        plan = task_orchestrator.normalize_plan(self.valid_plan())
        self.assertEqual(plan["execution_state"], "planned")
        self.assertEqual(plan["steps"][0]["agent"], "coding")

    def test_sensitive_action_cannot_be_automatic(self):
        payload = self.valid_plan()
        payload["steps"][0]["title"] = "نشر التطبيق"
        plan = task_orchestrator.normalize_plan(payload)
        self.assertEqual(plan["steps"][0]["approval"], "confirm")
        self.assertEqual(plan["steps"][0]["risk"], "medium")

    def test_high_risk_step_cannot_be_automatically_queued(self):
        payload = self.valid_plan()
        payload["steps"][0]["risk"] = "high"
        payload["steps"][0]["approval"] = "automatic"
        plan = task_orchestrator.normalize_plan(payload)
        self.assertEqual(plan["steps"][0]["approval"], "confirm")

    def test_unknown_agent_is_rejected(self):
        payload = self.valid_plan()
        payload["steps"][0]["agent"] = "root"
        with self.assertRaises(ValueError):
            task_orchestrator.normalize_plan(payload)

    def test_duplicate_ids_are_rejected(self):
        payload = self.valid_plan()
        payload["steps"].append(dict(payload["steps"][0]))
        with self.assertRaises(ValueError):
            task_orchestrator.normalize_plan(payload)

    def test_missing_clarification_question_is_rejected(self):
        payload = self.valid_plan()
        payload["requires_user_input"] = True
        with self.assertRaises(ValueError):
            task_orchestrator.normalize_plan(payload)

    def test_model_cannot_invent_tool_commands(self):
        payload = self.valid_plan()
        payload["steps"][0]["tool"] = "shell; rm -rf /"
        with self.assertRaises(ValueError):
            task_orchestrator.normalize_plan(payload)


if __name__ == "__main__":
    unittest.main()
