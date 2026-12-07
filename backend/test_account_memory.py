import importlib.util
import os
import tempfile
import unittest
from pathlib import Path


class AccountMemoryTests(unittest.TestCase):
    def load_server(self, directory):
        previous = os.environ.get("JASSIM_DATA_DIR")
        os.environ["JASSIM_DATA_DIR"] = directory
        try:
            path = Path(__file__).with_name("server.py")
            spec = importlib.util.spec_from_file_location("jassim_account_memory_test", path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            return module
        finally:
            if previous is None:
                os.environ.pop("JASSIM_DATA_DIR", None)
            else:
                os.environ["JASSIM_DATA_DIR"] = previous

    def test_account_memory_is_persistent_and_owner_scoped(self):
        with tempfile.TemporaryDirectory() as tmp:
            server = self.load_server(tmp)
            server.set_account_memory("account-a", "يفضّل الشرح باللغة العربية")
            server.set_account_memory("account-a", "يعمل على مشروع JASSIM AI")
            server.set_account_memory("account-a", "يفضّل الشرح باللغة العربية")
            saved = server.get_account_memory("account-a")
            self.assertIn("يفضّل الشرح باللغة العربية", saved)
            self.assertIn("يعمل على مشروع JASSIM AI", saved)
            self.assertEqual(saved.count("يفضّل الشرح باللغة العربية"), 1)
            self.assertEqual(server.get_account_memory("account-b"), "")
            self.assertTrue(server.clear_account_memory("account-a"))
            self.assertEqual(server.get_account_memory("account-a"), "")
            self.assertEqual(server.get_account_memory("account-b"), "")

    def test_account_memory_requires_explicit_command_and_is_bounded(self):
        with tempfile.TemporaryDirectory() as tmp:
            server = self.load_server(tmp)
            self.assertEqual(server.account_memory_command("مرحبا"), ("", ""))
            self.assertEqual(
                server.account_memory_command("تذكر عني أن لغتي المفضلة العربية"),
                ("save", "لغتي المفضلة العربية"),
            )
            self.assertEqual(server.account_memory_command("ماذا تتذكر عني؟"), ("show", ""))
            server.set_account_memory("account-a", "a" * 1800)
            server.set_account_memory("account-a", "b" * 1800)
            with self.assertRaisesRegex(ValueError, "account_memory_limit_exceeded"):
                server.set_account_memory("account-a", "c" * 1500)
            with self.assertRaisesRegex(ValueError, "memory_content_must_be_text"):
                server.set_account_memory("account-a", {"not": "text"})

    def test_conversation_memory_commands_remain_separate(self):
        with tempfile.TemporaryDirectory() as tmp:
            server = self.load_server(tmp)
            self.assertEqual(server.memory_command("تذكر أن هذا للمحادثة الحالية"), ("save", "هذا للمحادثة الحالية"))
            self.assertEqual(server.memory_command("اعرض ذاكرة هذه المحادثة"), ("show", ""))
            self.assertEqual(server.memory_command("امسح ذاكرة هذه المحادثة"), ("clear", ""))
            self.assertEqual(server.account_memory_command("اعرض ذاكرة هذه المحادثة"), ("", ""))


if __name__ == "__main__":
    unittest.main()
