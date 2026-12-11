import unittest

import agents


class SpecialistAgentTests(unittest.TestCase):
    def test_general_mode_preserves_the_base_system_prompt(self):
        self.assertEqual(agents.system_prompt("base"), "base")
        self.assertEqual(agents.normalize_agent(None), "general")

    def test_all_specialist_modes_have_distinct_nonempty_instructions(self):
        modes = ("research", "coding", "analysis", "creative")
        prompts = [agents.system_prompt("base", mode) for mode in modes]
        self.assertEqual(len(set(prompts)), len(modes))
        for prompt in prompts:
            self.assertTrue(prompt.startswith("base\n\n"))
            self.assertGreater(len(prompt), len("base"))

    def test_unknown_and_non_string_modes_are_rejected(self):
        for value in ("admin", "ollama", 123, [], {}):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    agents.normalize_agent(value)

    def test_specialist_modes_keep_private_model_policy_in_base_prompt(self):
        base = "Use private Ollama only. Never use an external inference provider."
        for mode in ("research", "coding", "analysis", "creative"):
            with self.subTest(mode=mode):
                prompt = agents.system_prompt(base, mode)
                self.assertIn("private Ollama only", prompt)
                self.assertIn(agents.AGENT_LABELS[mode], prompt)


if __name__ == "__main__":
    unittest.main()
