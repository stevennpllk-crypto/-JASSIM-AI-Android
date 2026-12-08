import importlib.util
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from http.server import BaseHTTPRequestHandler

BACKEND = Path(__file__).resolve().parent
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))
SPEC = importlib.util.spec_from_file_location("jassim_observability_server", BACKEND / "server.py")
server = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(server)


class RequestObservabilityTests(unittest.TestCase):
    def test_each_request_receives_an_opaque_id(self):
        handler = server.Handler.__new__(server.Handler)
        with patch.object(BaseHTTPRequestHandler, "handle_one_request", lambda self: None):
            handler.handle_one_request()
        self.assertRegex(handler.request_id, r"^[0-9a-f]{16}$")

    def test_request_id_is_returned_as_response_header(self):
        handler = server.Handler.__new__(server.Handler)
        handler.headers = {}
        handler.request_id = "0123456789abcdef"
        sent = []
        handler.send_header = lambda name, value: sent.append((name, value))
        with patch.object(BaseHTTPRequestHandler, "end_headers", lambda self: None):
            handler.end_headers()
        self.assertIn(("X-Request-ID", "0123456789abcdef"), sent)

    def test_access_log_is_structured_and_omits_query_string(self):
        handler = server.Handler.__new__(server.Handler)
        handler.request_id = "0123456789abcdef"
        handler.command = "GET"
        handler.path = "/health?token=must-not-be-logged"
        output = []
        with patch("builtins.print", lambda value, **kwargs: output.append(value)):
            handler.log_message('"%s" %s %s', "GET /health?token=must-not-be-logged HTTP/1.1", "200", "2")
        event = json.loads(output[0])
        self.assertEqual(event["event"], "http_access")
        self.assertEqual(event["request_id"], "0123456789abcdef")
        self.assertEqual(event["method"], "GET")
        self.assertEqual(event["path"], "/health")
        self.assertEqual(event["status"], 200)
        self.assertNotIn("must-not-be-logged", output[0])


if __name__ == "__main__":
    unittest.main()
