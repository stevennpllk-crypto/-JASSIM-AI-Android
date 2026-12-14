import unittest
from unittest.mock import patch

import tool_runtime


class ToolRuntimeTests(unittest.TestCase):
    def test_catalog_contains_only_allow_listed_tools(self):
        ids = {item["id"] for item in tool_runtime.list_tools()}
        self.assertEqual(ids, set(tool_runtime._HANDLERS))

    def test_unknown_tool_is_rejected(self):
        with self.assertRaises(ValueError):
            tool_runtime.execute_tool("shell.exec", {"query": "whoami"})

    def test_arbitrary_arguments_are_rejected(self):
        with self.assertRaises(ValueError):
            tool_runtime.execute_tool("research.wikipedia", {
                "query": "test",
                "url": "https://example.invalid"
            })

    def test_query_is_bounded(self):
        with self.assertRaises(ValueError):
            tool_runtime.execute_tool("research.wikipedia", {"query": "x" * 301})

    @patch("tool_runtime.connectors.run_connector")
    def test_registered_tool_uses_fixed_connector(self, run_connector):
        run_connector.return_value = {"results": []}
        result = tool_runtime.execute_tool(
            "research.wikipedia", {"query": "JASSIM"}
        )
        run_connector.assert_called_once_with("wikipedia", "JASSIM")
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["side_effects"], "read_only")


if __name__ == "__main__":
    unittest.main()
