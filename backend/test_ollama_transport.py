import unittest
from urllib.error import HTTPError
from urllib.request import Request

from ollama_transport import SameOriginRedirectHandler, validate_ollama_url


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


if __name__ == "__main__":
    unittest.main()
