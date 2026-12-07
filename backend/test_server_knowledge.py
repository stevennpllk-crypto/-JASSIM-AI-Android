import unittest
from unittest.mock import patch

import server


class KnowledgeContextTests(unittest.TestCase):
    def test_context_uses_only_requested_owner_and_keeps_source_attribution(self):
        document = {
            "title": "Stellar evolution",
            "content": "Stars form when dense gas clouds collapse under gravity.",
            "source_url": "https://example.org/stellar-evolution",
            "license_name": "CC BY 4.0",
        }
        with patch.object(server.KNOWLEDGE_STORE, "search", return_value=[document]) as search:
            context = server.build_knowledge_context("account-17", "كيف تتكوّن النجوم؟")
        search.assert_called_once_with("account-17", "كيف تتكوّن النجوم؟", limit=5)
        self.assertEqual(context["role"], "system")
        self.assertIn("Stellar evolution", context["content"])
        self.assertIn("https://example.org/stellar-evolution", context["content"])
        self.assertIn("CC BY 4.0", context["content"])
        self.assertIn("محتوى غير موثوق", context["content"])

    def test_empty_knowledge_does_not_change_chat_context(self):
        with patch.object(server.KNOWLEDGE_STORE, "search", return_value=[]):
            self.assertIsNone(server.build_knowledge_context("account-17", "سؤال بلا مصادر"))

    def test_knowledge_failure_does_not_break_private_chat(self):
        with patch.object(server.KNOWLEDGE_STORE, "search", side_effect=OSError("database unavailable")):
            self.assertIsNone(server.build_knowledge_context("account-17", "سؤال"))


if __name__ == "__main__":
    unittest.main()
