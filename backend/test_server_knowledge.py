import unittest
from unittest.mock import patch

import server
from knowledge import SHARED_KNOWLEDGE_OWNER


class KnowledgeContextTests(unittest.TestCase):
    def test_context_uses_private_and_shared_sources_with_attribution(self):
        private = {
            "title": "Private notes",
            "content": "Personal observation.",
            "source_url": "https://example.org/private",
            "license_name": "User supplied",
        }
        shared = {
            "title": "Stellar evolution",
            "content": "Stars form when dense gas clouds collapse under gravity.",
            "source_url": "https://example.org/stellar-evolution",
            "license_name": "CC BY 4.0",
        }

        def search(owner_id, query, limit):
            if owner_id == "account-17":
                return [private]
            if owner_id == SHARED_KNOWLEDGE_OWNER:
                return [shared]
            return []

        with patch.object(server.KNOWLEDGE_STORE, "search", side_effect=search) as mocked:
            context = server.build_knowledge_context("account-17", "كيف تتكوّن النجوم؟")

        self.assertEqual(mocked.call_count, 2)
        self.assertEqual(mocked.call_args_list[0].args[0], "account-17")
        self.assertEqual(mocked.call_args_list[1].args[0], SHARED_KNOWLEDGE_OWNER)
        self.assertEqual(context["role"], "system")
        self.assertIn("Private notes", context["content"])
        self.assertIn("Stellar evolution", context["content"])
        self.assertIn("https://example.org/stellar-evolution", context["content"])
        self.assertIn("CC BY 4.0", context["content"])
        self.assertIn("محتوى غير موثوق", context["content"])
        self.assertIn("مرجع مشترك", context["content"])

    def test_empty_knowledge_does_not_change_chat_context(self):
        with patch.object(server.KNOWLEDGE_STORE, "search", return_value=[]):
            self.assertIsNone(server.build_knowledge_context("account-17", "سؤال بلا مصادر"))

    def test_knowledge_failure_does_not_break_private_chat(self):
        with patch.object(server.KNOWLEDGE_STORE, "search", side_effect=OSError("database unavailable")):
            self.assertIsNone(server.build_knowledge_context("account-17", "سؤال"))


if __name__ == "__main__":
    unittest.main()
