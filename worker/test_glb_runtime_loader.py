import json
import unittest
from pathlib import Path


ROOT = Path("unity/JASSIMUnityEngine")


class GlbRuntimeLoaderSourceTests(unittest.TestCase):
    def test_project_pins_gltfast_package(self):
        manifest = json.loads((ROOT / "Packages/manifest.json").read_text(encoding="utf-8"))
        self.assertIn("com.unity.cloud.gltfast", manifest["dependencies"])
        self.assertEqual(manifest["dependencies"]["com.unity.cloud.gltfast"], "6.21.0")

    def test_runtime_assembly_references_gltfast_package_assembly(self):
        asmdef = json.loads((ROOT / "Assets/JASSIM/Runtime/JASSIMUnityEngine.asmdef").read_text(encoding="utf-8"))
        self.assertIn("glTFast", asmdef["references"])

    def test_runtime_loader_uses_gltfast_and_instantiates_main_scene(self):
        source = (ROOT / "Assets/JASSIM/Runtime/Assets/GlbRuntimeLoader.cs").read_text(encoding="utf-8")
        self.assertIn("using GLTFast;", source)
        self.assertIn("new GltfImport()", source)
        self.assertIn("await candidate.Load(normalized)", source)
        self.assertIn("await candidate.InstantiateMainSceneAsync(target)", source)

    def test_loader_disposes_failed_replaced_and_destroyed_imports(self):
        source = (ROOT / "Assets/JASSIM/Runtime/Assets/GlbRuntimeLoader.cs").read_text(encoding="utf-8")
        self.assertIn("candidate?.Dispose();", source)
        self.assertIn("previousImport?.Dispose();", source)
        self.assertIn("activeImport?.Dispose();", source)

    def test_loader_rejects_non_https_non_file_uri_schemes(self):
        source = (ROOT / "Assets/JASSIM/Runtime/Assets/GlbRuntimeLoader.cs").read_text(encoding="utf-8")
        self.assertIn("uri.Scheme == Uri.UriSchemeHttps", source)
        self.assertIn("uri.IsFile", source)
        self.assertIn("return false;", source)


if __name__ == "__main__":
    unittest.main()
