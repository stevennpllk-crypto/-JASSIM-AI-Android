import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from openai_transport import OpenAIResponsesClient


class OpenAIResponsesTransportTests(unittest.TestCase):
    def test_response_parsing_and_server_side_secret(self):
        client = OpenAIResponsesClient("test-server-secret", "gpt-6.2-sol")
        captured = {}
        class FakeResponse:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, limit): return json.dumps({"output_text": "مرحبا من JASSIM"}).encode()
        def fake_urlopen(request, timeout):
            captured["url"] = request.full_url
            captured["auth"] = request.get_header("Authorization")
            captured["payload"] = json.loads(request.data.decode())
            return FakeResponse()
        with patch("urllib.request.urlopen", side_effect=fake_urlopen):
            answer = client.generate("system", [{"role": "user", "content": "مرحبا"}])
        self.assertEqual(answer, "مرحبا من JASSIM")
        self.assertEqual(captured["url"], "https://api.openai.com/v1/responses")
        self.assertEqual(captured["auth"], "Bearer test-server-secret")
        self.assertFalse(captured["payload"]["store"])
        self.assertNotIn("test-server-secret", json.dumps(captured["payload"]))

    def test_nested_output_content(self):
        client = OpenAIResponsesClient("secret", "gpt-6.2-sol")
        class FakeResponse:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, limit):
                return json.dumps({"output":[{"type":"message","content":[{"type":"output_text","text":"nested"}]}]}).encode()
        with patch("urllib.request.urlopen", return_value=FakeResponse()):
            self.assertEqual(client.generate("system", [{"role":"user","content":"x"}]), "nested")

    def test_missing_key_fails_closed(self):
        client = OpenAIResponsesClient("", "gpt-6.2-sol")
        with self.assertRaisesRegex(RuntimeError, "credential"):
            client.generate("system", [{"role":"user","content":"x"}])

    def test_error_does_not_leak_key(self):
        client = OpenAIResponsesClient("secret", "gpt-6.2-sol")
        error = HTTPError("https://api.openai.com/v1/responses", 401, "unauthorized", {}, None)
        with patch("urllib.request.urlopen", side_effect=error):
            with self.assertRaisesRegex(RuntimeError, "HTTP 401") as raised:
                client.generate("system", [{"role":"user","content":"x"}])
            self.assertNotIn("secret", str(raised.exception))


if __name__ == "__main__":
    unittest.main()
