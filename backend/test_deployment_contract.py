import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class SelfHostDeploymentContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
        cls.api_dockerfile = (ROOT / "Dockerfile.api").read_text(encoding="utf-8")
        cls.env_example = (ROOT / ".env.example").read_text(encoding="utf-8")
        cls.connection = (ROOT / "dashboard" / "connection.json").read_text(encoding="utf-8")

    def test_ollama_is_a_private_service_not_a_published_port(self):
        self.assertIn("ollama:", self.compose)
        self.assertIn("JASSIM_OLLAMA_URL: http://ollama:11434", self.compose)
        self.assertNotIn('"11434:11434"', self.compose)
        self.assertNotIn('"0.0.0.0:11434', self.compose)

    def test_api_is_bound_to_loopback_until_tls_proxy_is_configured(self):
        self.assertIn('127.0.0.1:${JASSIM_PORT:-8787}:8787', self.compose)

    def test_model_and_database_have_persistent_volumes(self):
        self.assertIn("ollama-models:/root/.ollama", self.compose)
        self.assertIn("jassim-data:/data", self.compose)
        self.assertIn("ollama-models:", self.compose)
        self.assertIn("jassim-data:", self.compose)

    def test_api_image_does_not_install_a_second_ollama_runtime(self):
        self.assertIn("psycopg[binary]", self.api_dockerfile)
        self.assertNotIn("ollama.com/install.sh", self.api_dockerfile)
        self.assertIn("Dockerfile.api", self.compose)

    def test_required_secrets_and_exact_cors_origin_are_explicit(self):
        self.assertIn("JASSIM_API_TOKEN", self.env_example)
        self.assertIn("JASSIM_CORS_ORIGIN", self.env_example)
        self.assertIn("JASSIM_API_TOKEN:", self.compose)
        self.assertIn("JASSIM_CORS_ORIGIN:", self.compose)

    def test_unverified_public_endpoint_remains_disabled(self):
        self.assertIn('"status": "unavailable"', self.connection)
        self.assertIn('"url": ""', self.connection)


if __name__ == "__main__":
    unittest.main()
