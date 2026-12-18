import unittest
from unittest.mock import patch

from astra_worker import ROLE_PROMPTS, generate_result, validate_service_url


class AstraWorkerTests(unittest.TestCase):
    def test_all_four_roles_have_instructions(self):
        self.assertEqual(set(ROLE_PROMPTS), {"planner", "engineer", "reviewer", "researcher"})

    def test_private_compose_service_url_is_allowed(self):
        self.assertEqual(
            validate_service_url("http://jassim-api:8787", {"jassim-api"}),
            "http://jassim-api:8787",
        )

    def test_external_plain_http_is_rejected(self):
        with self.assertRaises(ValueError):
            validate_service_url("http://example.com", {"localhost"})

    @patch("astra_worker.post_json")
    def test_worker_uses_shared_model_queue_not_direct_ollama(self, post):
        post.return_value = {"answer": "تمت المراجعة", "engine": "ollama", "model": "qwen"}
        result = generate_result(
            {"title": "Review", "description": "Check tests", "payload": {"scope": "backend"}},
            {
                "role": "reviewer",
                "api_url": "http://jassim-api:8787",
                "token": "test-token",
                "timeout_seconds": 30,
            },
        )
        self.assertEqual(result["output"], "تمت المراجعة")
        self.assertEqual(result["execution"], "shared_model_queue_response_only")
        args = post.call_args.args
        self.assertEqual(args[1], "/api/astra/infer")
        self.assertIn("Review", args[3]["prompt"])



    def test_worker_timeout_supports_bounded_queue_and_model_wait(self):
        import os
        from unittest.mock import patch
        from astra_worker import read_config

        with patch.dict(os.environ, {
            "ASTRA_AGENT_ROLE": "planner",
            "ASTRA_AGENT_ID": "planner-test",
            "ASTRA_WORKER_TOKEN": "fake-session-token",
            "ASTRA_MODEL_TIMEOUT": "1500",
            "ASTRA_API_URL": "http://jassim-api:8787",
        }, clear=False):
            config = read_config()
        self.assertEqual(config["timeout_seconds"], 1500)


if __name__ == "__main__":
    unittest.main()
