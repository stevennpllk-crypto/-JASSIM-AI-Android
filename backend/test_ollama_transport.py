import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.error import HTTPError
from urllib.request import Request

from ollama_transport import SameOriginRedirectHandler, build_ollama_opener, validate_ollama_url


class OllamaTransportSecurityTests(unittest.TestCase):
    def test_https_remote_is_allowed(self):
        parsed = validate_ollama_url("https://ollama.example:443")
        self.assertEqual(parsed.scheme, "https")
        self.assertEqual(parsed.hostname, "ollama.example")

    def test_http_loopback_is_allowed(self):
        for url in (
            "http://127.0.0.1:11434",
            "http://localhost:11434",
            "http://[::1]:11434",
        ):
            with self.subTest(url=url):
                self.assertEqual(validate_ollama_url(url).scheme, "http")

    def test_private_docker_compose_ollama_service_is_allowed(self):
        parsed = validate_ollama_url("http://ollama:11434")
        self.assertEqual(parsed.scheme, "http")
        self.assertEqual(parsed.hostname, "ollama")
        self.assertEqual(parsed.port, 11434)

    def test_other_http_hosts_and_ports_are_rejected(self):
        for url in (
            "http://ollama.example:11434",
            "http://ollama:11435",
            "http://ollama",
        ):
            with self.subTest(url=url):
                with self.assertRaisesRegex(ValueError, "must use HTTPS"):
                    validate_ollama_url(url)

    def test_remote_http_is_rejected(self):
        for url in (
            "http://ollama.example:11434",
            "http://192.0.2.10:11434",
            "http://[2001:db8::1]:11434",
        ):
            with self.subTest(url=url):
                with self.assertRaisesRegex(ValueError, "must use HTTPS"):
                    validate_ollama_url(url)

    def test_embedded_credentials_query_and_fragment_are_rejected(self):
        invalid = (
            "https://user:password@ollama.example",
            "https://ollama.example/path?token=secret",
            "https://ollama.example/path#fragment",
        )
        for url in invalid:
            with self.subTest(url=url):
                with self.assertRaises(ValueError):
                    validate_ollama_url(url)

    def test_invalid_scheme_host_and_port_are_rejected(self):
        for url in ("ftp://ollama.example", "https:///missing-host", "https://host:99999"):
            with self.subTest(url=url):
                with self.assertRaises(ValueError):
                    validate_ollama_url(url)

    def test_same_origin_https_redirect_is_allowed(self):
        handler = SameOriginRedirectHandler()
        request = Request(
            "https://ollama.example/api/chat",
            headers={"Authorization": "Bearer test-only"},
        )
        redirected = handler.redirect_request(
            request, None, 302, "Found", {}, "https://ollama.example/v1/chat"
        )
        self.assertIsNotNone(redirected)
        self.assertEqual(redirected.full_url, "https://ollama.example/v1/chat")
        self.assertEqual(redirected.get_header("Authorization"), "Bearer test-only")

    def test_cross_origin_redirect_is_blocked_before_credentials_can_be_forwarded(self):
        handler = SameOriginRedirectHandler()
        request = Request(
            "https://ollama.example/api/chat",
            headers={"Authorization": "Bearer test-only"},
        )
        with self.assertRaises(HTTPError):
            handler.redirect_request(
                request, None, 302, "Found", {}, "https://attacker.example/collect"
            )

    def test_https_to_http_downgrade_redirect_is_blocked(self):
        handler = SameOriginRedirectHandler()
        request = Request(
            "https://ollama.example/api/chat",
            headers={"Authorization": "Bearer test-only"},
        )
        with self.assertRaises(HTTPError):
            handler.redirect_request(
                request, None, 302, "Found", {}, "http://ollama.example/api/chat"
            )



class BearerProxyHandler(BaseHTTPRequestHandler):
    expected_token = "proxy-test-secret"

    def log_message(self, fmt, *args):
        pass

    def _authorize(self):
        if self.headers.get("Authorization") != "Bearer " + self.expected_token:
            self.send_response(401)
            self.end_headers()
            return False
        return True

    def _ok(self, payload):
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if not self._authorize():
            return
        if self.path == "/api/tags":
            self._ok({"models": [{"name": "qwen3.5:4b"}]})
        elif self.path == "/api/ps":
            self._ok({"models": [{"name": "qwen3.5:4b"}]})
        else:
            self.send_error(404)

    def do_POST(self):
        if not self._authorize():
            return
        self._ok({"message": {"content": "proxy authenticated"}})


class BearerProxyIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), BearerProxyHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = "http://127.0.0.1:" + str(cls.server.server_port)
        cls.opener = build_ollama_opener()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def test_proxy_accepts_correct_bearer_for_chat_and_readiness(self):
        for path, method, data in (
            ("/api/tags", "GET", None),
            ("/api/ps", "GET", None),
            ("/api/chat", "POST", b'{"model":"test","messages":[]}'),
        ):
            with self.subTest(path=path):
                request = Request(
                    self.base + path,
                    data=data,
                    headers={"Authorization": "Bearer proxy-test-secret"},
                    method=method,
                )
                with self.opener.open(request, timeout=3) as response:
                    self.assertEqual(response.status, 200)

    def test_proxy_rejects_wrong_or_missing_bearer(self):
        for token in (None, "Bearer incorrect"):
            with self.subTest(token_present=token is not None):
                headers = {} if token is None else {"Authorization": token}
                request = Request(self.base + "/api/tags", headers=headers)
                with self.assertRaises(HTTPError) as denied:
                    self.opener.open(request, timeout=3)
                self.assertEqual(denied.exception.code, 401)


if __name__ == "__main__":
    unittest.main()
