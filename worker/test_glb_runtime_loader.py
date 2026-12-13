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

    def test_unity_scene_generator_wires_glb_models_to_runtime_loader(self):
        source = (ROOT / "Assets/Editor/EngineJobEntrypoint.cs").read_text(encoding="utf-8")
        self.assertIn("public ModelSpec[] models;", source)
        self.assertIn("private const int MaxModels = 32;", source)
        self.assertIn("anchor.AddComponent<GlbRuntimeLoader>()", source)
        self.assertIn('FindProperty("sourceUri").stringValue = item.uri', source)
        self.assertIn('FindProperty("loadOnStart").boolValue = true', source)
        self.assertIn("ValidateSpecs(specs, models);", source)

    def test_glb_scene_job_rejects_unsafe_uri_and_invalid_transforms_before_scene_replacement(self):
        source = (ROOT / "Assets/Editor/EngineJobEntrypoint.cs").read_text(encoding="utf-8")
        validation = source.index("ValidateSpecs(specs, models);")
        scene_replacement = source.index("EditorSceneManager.NewScene", validation)
        self.assertLess(validation, scene_replacement)
        self.assertIn("uri.Scheme != Uri.UriSchemeHttps && !uri.IsFile", source)
        self.assertIn("item.scale <= 0.01f || item.scale > MaxScale", source)


if __name__ == "__main__":
    unittest.main()
