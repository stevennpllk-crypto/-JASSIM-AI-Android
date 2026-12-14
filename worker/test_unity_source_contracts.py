import re
import unittest
from pathlib import Path


UNITY_RUNTIME = (
    Path(__file__).resolve().parents[1]
    / "unity"
    / "JASSIMUnityEngine"
    / "Assets"
    / "JASSIM"
    / "Runtime"
)


class UnityRuntimeContractTests(unittest.TestCase):
    def test_active_engine_types_have_one_definition(self):
        sources = list(UNITY_RUNTIME.rglob("*.cs"))
        for type_name in ("EngineCommand", "EngineJob", "EngineApiClient"):
            with self.subTest(type_name=type_name):
                definitions = [
                    source
                    for source in sources
                    if re.search(
                        r"\b(?:class|struct|interface|enum)\s+"
                        + type_name
                        + r"\b",
                        source.read_text(encoding="utf-8"),
                    )
                ]
                self.assertEqual(
                    len(definitions),
                    1,
                    f"{type_name} must have exactly one active definition: {definitions}",
                )

    def test_job_tracker_uses_active_job_identifier(self):
        tracker = (
            UNITY_RUNTIME / "Jobs" / "EngineJobTracker.cs"
        ).read_text(encoding="utf-8")
        self.assertIn("job.job_id", tracker)
        self.assertNotIn("job.jobId", tracker)

    def test_active_api_client_implements_job_transport(self):
        client = (
            UNITY_RUNTIME / "EngineApiClient.cs"
        ).read_text(encoding="utf-8")
        self.assertIn("class EngineApiClient : MonoBehaviour, IEngineJobTransport", client)


if __name__ == "__main__":
    unittest.main()
