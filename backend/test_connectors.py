import unittest
from unittest.mock import patch
import connectors

class ConnectorTests(unittest.TestCase):
    def test_catalog_contains_keyless_global_sources(self):
        ids = {item["id"] for item in connectors.CATALOG if item["enabled"]}
        self.assertTrue({"wikipedia", "arxiv", "crossref", "github", "open_meteo"}.issubset(ids))

    def test_rejects_empty_and_oversized_queries(self):
        with self.assertRaises(ValueError):
            connectors.run_connector("wikipedia", " ")
        with self.assertRaises(ValueError):
            connectors.run_connector("wikipedia", "x" * 301)

    def test_rejects_unknown_connector(self):
        with self.assertRaises(ValueError):
            connectors.run_connector("unknown", "hello")

    @patch("connectors._get_json")
    def test_github_results_are_normalized(self, get_json):
        get_json.return_value = {"items": [{
            "full_name": "openai/example",
            "description": "Example project",
            "html_url": "https://github.com/openai/example"
        }]}
        result = connectors.run_connector("github", "example")
        self.assertEqual(result["results"][0]["title"], "openai/example")
        self.assertEqual(result["results"][0]["url"], "https://github.com/openai/example")

    @patch("connectors._get_json")
    @patch("connectors.run_connector")
    def test_research_context_contains_only_real_returned_https_sources(self, run):
        run.side_effect = [
            {"connector": "wikipedia", "results": [{
                "title": "Solar System", "snippet": "A star and orbiting bodies.",
                "url": "https://en.wikipedia.org/wiki/Solar_System"
            }]},
            {"connector": "crossref", "results": [{
                "title": "Planetary science", "snippet": "An academic record.",
                "url": "https://doi.org/10.1234/example"
            }]}
        ]
        context = connectors.build_research_context("solar system")
        self.assertIn("بيانات مرجعية غير موثوقة", context)
        self.assertIn("https://en.wikipedia.org/wiki/Solar_System", context)
        self.assertIn("https://doi.org/10.1234/example", context)
        self.assertEqual(run.call_count, 2)

    @patch("connectors.run_connector")
    def test_research_context_reports_source_failure_without_fabricating_links(self, run):
        run.side_effect = [RuntimeError("offline"), {"connector": "crossref", "results": []}]
        context = connectors.build_research_context("test topic")
        self.assertIn("تعذر الوصول إلى ويكيبيديا", context)
        self.assertIn("لم تتوفر أي نتيجة موثقة", context)
        self.assertNotIn("https://", context)

    def test_weather_uses_geocoding_then_forecast(self, get_json):
        get_json.side_effect = [
            {"results": [{"name": "Mahdia", "country": "Tunisia", "latitude": 35.5, "longitude": 11.0}]},
            {"current": {"temperature_2m": 22}, "daily": {"time": []}, "current_units": {"temperature_2m": "°C"}}
        ]
        result = connectors.run_connector("open_meteo", "Mahdia")
        self.assertIn("Mahdia", result["location"])
        self.assertEqual(result["current"]["temperature_2m"], 22)
        self.assertEqual(get_json.call_count, 2)

if __name__ == "__main__":
    unittest.main()
