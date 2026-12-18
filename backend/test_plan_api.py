import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import server


class TaskPlanningApiTests(unittest.TestCase):
    def make_handler(self, identity=None, body=None):
        raw = json.dumps(body or {}).encode("utf-8")
        handler = server.Handler.__new__(server.Handler)
        handler.path = "/api/plan"
        handler.command = "POST"
        handler.request_id = "plan-test"
        handler.headers = {"Content-Length": str(len(raw))}
        handler.rfile = io.BytesIO(raw)
        handler.current_identity = lambda: identity
        handler.rate_limited = lambda _identity=None: False
        handler.response = None
        handler.send_json = lambda status, payload: setattr(
            handler, "response", (status, payload)
        )
        return handler

    def valid_model_plan(self):
        return {
            "goal": "إنشاء واجهة مشروع",
            "summary": "تقسيم العمل إلى خطوة آمنة قابلة للمراجعة.",
            "steps": [{
                "id": "s1",
                "title": "فحص بنية المشروع",
                "description": "راجع الملفات الحالية وحدد نقاط البداية.",
                "agent": "analysis",
                "tool": "none",
                "risk": "low",
                "approval": "automatic",
                "acceptance_criteria": ["تقرير يتضمن الملفات الأساسية"],
            }],
            "requires_user_input": False,
            "questions": [],
        }

    def test_requires_authenticated_account(self):
        handler = self.make_handler(None, {"prompt": "حلل المشروع"})
        handler.do_POST()
        self.assertEqual(handler.response[0], 401)

    @patch("server.generate_answer")
    def test_plans_with_private_ollama_and_returns_validated_plan(self, generate):
        generate.return_value = (
            json.dumps(self.valid_model_plan(), ensure_ascii=False),
            "ollama",
        )
        handler = self.make_handler(
            {"user_id": "user-1"},
            {"prompt": "قسّم تطوير المشروع إلى خطوات آمنة."},
        )
        handler.do_POST()
        self.assertEqual(handler.response[0], 200)
        self.assertEqual(handler.response[1]["inference_engine"], "private-ollama-only")
        self.assertEqual(handler.response[1]["execution_state"], "planned")
        self.assertEqual(len(handler.response[1]["plan"]["steps"]), 1)
        self.assertIn("مخطط المهام المركزي", generate.call_args.args[0][0]["content"])

    def test_prompt_length_is_bounded_before_model_call(self):
        with patch("server.generate_answer") as generate:
            handler = self.make_handler(
                {"user_id": "user-1"},
                {"prompt": "x" * 12001},
            )
            handler.do_POST()
        self.assertEqual(handler.response[0], 400)
        generate.assert_not_called()

    @patch("server.generate_answer")
    def test_invalid_model_plan_is_not_returned_as_executable(self, generate):
        generate.return_value = ('{"goal":"bad","steps":[]}', "ollama")
        handler = self.make_handler(
            {"user_id": "user-1"},
            {"prompt": "أنشئ خطة"},
        )
        handler.do_POST()
        self.assertEqual(handler.response[0], 502)
        self.assertEqual(handler.response[1]["execution_state"], "not_started")

    @patch("server.generate_answer")
    def test_private_model_unavailable_does_not_fallback(self, generate):
        generate.return_value = ("private model unavailable", "unavailable")
        handler = self.make_handler(
            {"user_id": "user-1"},
            {"prompt": "أنشئ خطة"},
        )
        handler.do_POST()
        self.assertEqual(handler.response[0], 503)
        self.assertEqual(handler.response[1]["error"], "private_model_unavailable")
        self.assertEqual(handler.response[1]["execution_state"], "not_started")


if __name__ == "__main__":
    unittest.main()
