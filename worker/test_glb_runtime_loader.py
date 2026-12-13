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
        self.assertIn("await target.LoadGltfBinary(data)", source)
        self.assertIn("UnityWebRequest.Get(path)", source)
        self.assertIn("Application.streamingAssetsPath", source)
        self.assertIn('new GameObject("JASSIM GLB Instance")', source)
        self.assertIn("await candidate.InstantiateMainSceneAsync(candidateRoot)", source)
        self.assertIn("activeInstanceRoot = candidateRoot;", source)
        self.assertIn("previousRoot.gameObject.SetActive(false);", source)
        self.assertIn("if (candidateRoot != null)", source)
        self.assertIn("A failed replacement", source)

    def test_loader_disposes_failed_replaced_and_destroyed_imports(self):
        source = (ROOT / "Assets/JASSIM/Runtime/Assets/GlbRuntimeLoader.cs").read_text(encoding="utf-8")
        self.assertIn("candidate?.Dispose();", source)
        self.assertIn("previousImport?.Dispose();", source)
        self.assertIn("activeImport?.Dispose();", source)

    def test_runtime_loader_keeps_safe_streaming_and_https_support(self):
        source = (ROOT / "Assets/JASSIM/Runtime/Assets/GlbRuntimeLoader.cs").read_text(encoding="utf-8")
        self.assertIn('private const string StreamingPrefix = "streamingassets://";', source)
        self.assertIn("IsSafeStreamingPath(relative)", source)
        self.assertIn("uri.Scheme == Uri.UriSchemeHttps", source)
        self.assertIn("!string.IsNullOrWhiteSpace(uri.Host)", source)
        self.assertIn("string.IsNullOrEmpty(uri.UserInfo)", source)
        self.assertNotIn("uri.IsFile", source)
        self.assertNotIn("Uri.UriSchemeFile", source)
        self.assertIn('segment == ".."', source)
        self.assertIn("return false;", source)

    def test_unity_catalog_validator_verifies_declared_sha256_against_file_bytes(self):
        source = (ROOT / "Assets/JASSIM/Editor/AssetCatalogValidator.cs").read_text(encoding="utf-8")
        self.assertIn("using System.Security.Cryptography;", source)
        self.assertIn("SHA256.Create()", source)
        self.assertIn("sha256.ComputeHash(stream)", source)
        self.assertIn("StringComparison.OrdinalIgnoreCase", source)
        self.assertIn("GLB SHA-256 mismatch", source)

    def test_untrusted_scene_jobs_cannot_read_worker_local_file_uris(self):
        source = (ROOT / "Assets/Editor/EngineJobEntrypoint.cs").read_text(encoding="utf-8")
        validation = source.split("private static bool IsAllowedModelUri", 1)[1].split(
            "private static void IncludeBounds", 1
        )[0]
        self.assertIn("return uri.Scheme == Uri.UriSchemeHttps;", validation)
        self.assertNotIn("uri.IsFile", validation)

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
        self.assertIn("IsAllowedModelUri(item.uri)", source)
        self.assertIn('value.StartsWith(streamingPrefix, StringComparison.Ordinal)', source)
        self.assertIn('relative.StartsWith("JASSIMModels/", StringComparison.Ordinal)', source)
        self.assertIn('segment == ".."', source)
        self.assertIn("item.scale <= 0.01f || item.scale > MaxScale", source)



class ProjectCatalogSourceTests(unittest.TestCase):
    def test_project_catalog_handles_null_serialized_list_and_null_entries(self):
        source = (ROOT / "Assets/JASSIM/Runtime/Projects/ProjectCatalog.cs").read_text(encoding="utf-8")
        self.assertIn("private void EnsureProjects()", source)
        self.assertIn("if (projects == null)", source)
        self.assertIn("existing != null", source)
        self.assertIn("candidate != null", source)

    def test_project_catalog_supports_add_get_update_and_remove(self):
        source = (ROOT / "Assets/JASSIM/Runtime/Projects/ProjectCatalog.cs").read_text(encoding="utf-8")
        for method in ("TryAdd(", "TryGet(", "TryUpdate(", "TryRemove("):
            self.assertIn(method, source)
        self.assertIn("StringComparison.OrdinalIgnoreCase", source)
        self.assertIn("project.name = name.Trim();", source)
        self.assertIn("projects.RemoveAt(i);", source)

    def test_project_catalog_validates_metadata_before_mutation(self):
        source = (ROOT / "Assets/JASSIM/Runtime/Projects/ProjectCatalog.cs").read_text(encoding="utf-8")
        self.assertIn("!EngineValidation.IsValidId(id)", source)
        self.assertIn("value.Trim().Length > 128", source)
        self.assertIn("!EngineValidation.IsValidId(template)", source)
        self.assertIn("value.Length <= 64", source)



class ProjectManagerEditorSourceTests(unittest.TestCase):
    def test_project_manager_exposes_create_select_update_delete_and_scene_open_actions(self):
        source = (ROOT / "Assets/JASSIM/Editor/JASSIMProjectWindow.cs").read_text(encoding="utf-8")
        for token in ("CreateProject()", "UpdateProject()", "DeleteProject()", "OpenStarterScene()", "CreateOrOpenProjectScene()"):
            self.assertIn(token, source)
        self.assertIn('MenuItem("JASSIM/Projects/Project Manager")', source)
        self.assertIn("EditorSceneManager.OpenScene", source)

    def test_project_manager_creates_deterministic_scene_inside_selected_project_workspace(self):
        source = (ROOT / "Assets/JASSIM/Editor/JASSIMProjectWindow.cs").read_text(encoding="utf-8")
        self.assertIn('"Assets/JASSIM/Projects/" + project.projectId', source)
        self.assertIn('"/Scenes"', source)
        self.assertIn('"/Assets/Materials"', source)
        self.assertIn('"/Assets/Models"', source)
        self.assertIn('"/Assets/Textures"', source)
        self.assertIn('"/Scripts"', source)
        self.assertIn('"/Settings"', source)
        self.assertIn('"/Main.unity"', source)
        self.assertIn("EditorSceneManager.NewScene", source)
        self.assertIn("EditorSceneManager.SaveScene(scene, scenePath)", source)
        self.assertIn('FindProperty("targetCamera")', source)
        self.assertIn('FindProperty("keyLight")', source)

    def test_project_manager_persists_catalog_asset_and_records_undo(self):
        source = (ROOT / "Assets/JASSIM/Editor/JASSIMProjectWindow.cs").read_text(encoding="utf-8")
        self.assertIn('Assets/JASSIM/Projects/ProjectCatalog.asset', source)
        self.assertIn("AssetDatabase.CreateAsset(catalog, CatalogPath)", source)
        self.assertIn("AssetDatabase.SaveAssets()", source)
        self.assertIn("Undo.RecordObject(catalog", source)
        self.assertIn("EditorUtility.SetDirty(catalog)", source)

    def test_project_manager_delete_does_not_claim_to_delete_external_files(self):
        source = (ROOT / "Assets/JASSIM/Editor/JASSIMProjectWindow.cs").read_text(encoding="utf-8")
        self.assertIn("This does not delete external project files.", source)
        self.assertIn("catalog.TryRemove(selectedProjectId", source)



class ProjectCatalogMetadataValidationTests(unittest.TestCase):
    def test_add_requires_valid_name_template_and_iso_timestamps(self):
        source = (ROOT / "Assets/JASSIM/Runtime/Projects/ProjectCatalog.cs").read_text(encoding="utf-8")
        self.assertIn("if (!IsValidProject(project))", source)
        self.assertIn("IsValidName(project.name)", source)
        self.assertIn("EngineValidation.IsValidId(project.template)", source)
        self.assertIn("IsValidTimestamp(project.createdAt)", source)
        self.assertIn("IsValidTimestamp(project.updatedAt)", source)

    def test_project_name_rejects_control_characters_and_oversized_values(self):
        source = (ROOT / "Assets/JASSIM/Runtime/Projects/ProjectCatalog.cs").read_text(encoding="utf-8")
        self.assertIn("value.Trim().Length > 128", source)
        self.assertIn("char.IsControl(value[i])", source)

    def test_timestamp_validation_uses_invariant_datetime_offset_parser(self):
        source = (ROOT / "Assets/JASSIM/Runtime/Projects/ProjectCatalog.cs").read_text(encoding="utf-8")
        self.assertIn("DateTimeOffset.TryParse", source)
        self.assertIn("CultureInfo.InvariantCulture", source)
        self.assertIn("DateTimeStyles.None", source)

    def test_update_validates_all_metadata_before_mutating_project(self):
        source = (ROOT / "Assets/JASSIM/Runtime/Projects/ProjectCatalog.cs").read_text(encoding="utf-8")
        validation = source.index("public bool TryUpdate(")
        mutation = source.index("project.name = name.Trim();", validation)
        self.assertLess(validation, mutation)
        self.assertIn("!IsValidName(name)", source[validation:mutation])
        self.assertIn("!IsValidTimestamp(updatedAt)", source[validation:mutation])



class JASSIMSceneEditorTests(unittest.TestCase):
    def test_scene_editor_has_hierarchy_primitive_creation_and_transform_inspector(self):
        source = (ROOT / "Assets/JASSIM/Editor/JASSIMSceneEditorWindow.cs").read_text(encoding="utf-8")
        self.assertIn('MenuItem("JASSIM/Scene Editor")', source)
        self.assertIn("DrawObjectTree", source)
        self.assertIn("GameObject.CreatePrimitive(type)", source)
        self.assertIn('Vector3Field("Position"', source)
        self.assertIn('Vector3Field("Rotation"', source)
        self.assertIn('Vector3Field("Scale"', source)

    def test_scene_editor_exposes_move_rotate_scale_and_pivot_controls(self):
        source = (ROOT / "Assets/JASSIM/Editor/JASSIMSceneEditorWindow.cs").read_text(encoding="utf-8")
        self.assertIn('GUILayout.Button("Move"', source)
        self.assertIn('GUILayout.Button("Rotate"', source)
        self.assertIn('GUILayout.Button("Scale"', source)
        self.assertIn('GUILayout.Button("Universal"', source)
        self.assertIn('Tools.current = tool', source)
        self.assertIn('Tools.pivotRotation', source)
        self.assertIn('Selection.activeGameObject', source)

    def test_scene_editor_uses_undo_and_marks_scene_dirty(self):
        source = (ROOT / "Assets/JASSIM/Editor/JASSIMSceneEditorWindow.cs").read_text(encoding="utf-8")
        self.assertIn("Undo.RegisterCreatedObjectUndo", source)
        self.assertIn("Undo.RecordObject", source)
        self.assertIn("Undo.DestroyObjectImmediate", source)
        self.assertIn("EditorSceneManager.MarkSceneDirty", source)


class JASSIMAssetBrowserSourceTests(unittest.TestCase):
    def test_asset_browser_is_project_scoped_and_has_category_folders(self):
        source = (ROOT / "Assets/JASSIM/Editor/JASSIMAssetBrowserWindow.cs").read_text(encoding="utf-8")
        self.assertIn('MenuItem("JASSIM/Asset Browser")', source)
        self.assertIn('Assets/JASSIM/Projects/ProjectCatalog.asset', source)
        self.assertIn('"Models", "Materials", "Textures"', source)
        self.assertIn('"Assets/JASSIM/Projects/" + projectId + "/Assets/"', source)
        self.assertIn("EngineValidation.IsValidId(project.projectId)", source)

    def test_asset_browser_validates_extensions_and_imports_into_project_folder(self):
        source = (ROOT / "Assets/JASSIM/Editor/JASSIMAssetBrowserWindow.cs").read_text(encoding="utf-8")
        self.assertIn("EditorUtility.OpenFilePanel", source)
        self.assertIn("Extensions[category].Contains(extension)", source)
        self.assertIn("FileUtil.CopyFileOrDirectory(source, destination)", source)
        self.assertIn("AssetDatabase.ImportAsset(destination", source)
        self.assertIn("Guid.NewGuid()", source)

    def test_asset_browser_supports_asset_selection_and_folder_navigation(self):
        source = (ROOT / "Assets/JASSIM/Editor/JASSIMAssetBrowserWindow.cs").read_text(encoding="utf-8")
        self.assertIn("AssetDatabase.FindAssets", source)
        self.assertIn("Selection.activeObject = asset", source)
        self.assertIn("EditorGUIUtility.PingObject(asset)", source)
        self.assertIn("EditorUtility.RevealInFinder", source)


class JASSIMLightingEditorTests(unittest.TestCase):
    def test_lighting_editor_creates_directional_point_and_spot_lights(self):
        source = (ROOT / "Assets/JASSIM/Editor/JASSIMLightingEditorWindow.cs").read_text(encoding="utf-8")
        self.assertIn('MenuItem("JASSIM/Lighting Editor")', source)
        self.assertIn('EnumPopup("New Light Type"', source)
        self.assertIn('Undo.AddComponent<Light>(go)', source)
        self.assertIn('light.type = createType', source)

    def test_lighting_editor_exposes_color_intensity_range_spot_angle_and_shadows(self):
        source = (ROOT / "Assets/JASSIM/Editor/JASSIMLightingEditorWindow.cs").read_text(encoding="utf-8")
        self.assertIn('ColorField("Color"', source)
        self.assertIn('Slider("Intensity"', source)
        self.assertIn('Slider("Range"', source)
        self.assertIn('Slider("Spot Angle"', source)
        self.assertIn('EnumPopup("Shadows"', source)
        self.assertIn('Undo.RecordObject(selectedLight', source)
        self.assertIn('EditorSceneManager.MarkSceneDirty', source)


class JASSIMMaterialEditorTests(unittest.TestCase):
    def test_material_editor_is_project_scoped_and_creates_material_assets(self):
        source = (ROOT / "Assets/JASSIM/Editor/JASSIMMaterialEditorWindow.cs").read_text(encoding="utf-8")
        self.assertIn('MenuItem("JASSIM/Material Editor")', source)
        self.assertIn('Assets/JASSIM/Projects/ProjectCatalog.asset', source)
        self.assertIn('"Assets/JASSIM/Projects/" + project.projectId + "/Assets/Materials"', source)
        self.assertIn('AssetDatabase.CreateAsset(created, path)', source)

    def test_material_editor_supports_color_metallic_smoothness_and_assignment(self):
        source = (ROOT / "Assets/JASSIM/Editor/JASSIMMaterialEditorWindow.cs").read_text(encoding="utf-8")
        self.assertIn('ColorField("Base Color"', source)
        self.assertIn('Slider("Metallic"', source)
        self.assertIn('Slider("Smoothness"', source)
        self.assertIn('targetRenderer.sharedMaterial = material', source)
        self.assertIn('Undo.RecordObject(targetRenderer', source)
        self.assertIn('Undo.RecordObject(material', source)


class JASSIMGlbSceneBridgeTests(unittest.TestCase):
    def test_asset_browser_packages_project_glb_into_streaming_assets(self):
        source = (ROOT / "Assets/JASSIM/Editor/JASSIMAssetBrowserWindow.cs").read_text(encoding="utf-8")
        self.assertIn('".glb"', source)
        self.assertIn('"Assets/StreamingAssets"', source)
        self.assertIn('AssetDatabase.CopyAsset(assetPath, targetPath)', source)
        self.assertIn('EngineValidation.IsValidId(projectId)', source)
        self.assertIn('assetPath.StartsWith("Assets/JASSIM/Projects/" + projectId + "/"', source)

    def test_asset_browser_creates_runtime_loader_with_safe_packaged_uri(self):
        source = (ROOT / "Assets/JASSIM/Editor/JASSIMAssetBrowserWindow.cs").read_text(encoding="utf-8")
        self.assertIn("instance.AddComponent<GlbRuntimeLoader>()", source)
        self.assertIn('"sourceUri"', source)
        self.assertIn('"loadOnStart"', source)
        self.assertIn('"streamingassets://JASSIM/Projects/" + projectId + "/Models/"', source)
        self.assertIn("EditorSceneManager.MarkSceneDirty", source)

    def test_glb_scene_insertion_requires_the_owning_project_scene(self):
        source = (ROOT / "Assets/JASSIM/Editor/JASSIMAssetBrowserWindow.cs").read_text(encoding="utf-8")
        self.assertIn('SceneManager.GetActiveScene().path', source)
        self.assertIn('"Assets/JASSIM/Projects/" + projectId + "/Scenes/"', source)
        self.assertIn('activeScenePath.StartsWith(expectedScenePrefix, StringComparison.Ordinal)', source)
        self.assertIn("Open this project's scene from Project Manager", source)

    def test_glb_scene_insertion_validates_loader_properties_and_cleans_up_failed_package(self):
        source = (ROOT / "Assets/JASSIM/Editor/JASSIMAssetBrowserWindow.cs").read_text(encoding="utf-8")
        self.assertIn('serialized.FindProperty("sourceUri")', source)
        self.assertIn('serialized.FindProperty("loadOnStart")', source)
        self.assertIn('sourceProperty == null || loadProperty == null', source)
        self.assertIn("AssetDatabase.DeleteAsset(targetPath)", source)
        self.assertIn("Undo.RegisterCreatedObjectUndo(instance", source)


class JASSIMScenePreviewTests(unittest.TestCase):
    def test_scene_preview_exposes_play_pause_resume_and_stop_controls(self):
        source = (ROOT / "Assets/JASSIM/Editor/JASSIMScenePreviewWindow.cs").read_text(encoding="utf-8")
        self.assertIn('MenuItem("JASSIM/Scene Preview")', source)
        self.assertIn('EditorApplication.isPlaying = true', source)
        self.assertIn('EditorApplication.isPaused = !EditorApplication.isPaused', source)
        self.assertIn('EditorApplication.isPlaying = false', source)
        self.assertIn('EditorApplication.isPlayingOrWillChangePlaymode', source)

    def test_scene_preview_supports_main_camera_alignment_and_selection_framing(self):
        source = (ROOT / "Assets/JASSIM/Editor/JASSIMScenePreviewWindow.cs").read_text(encoding="utf-8")
        self.assertIn('Camera.main', source)
        self.assertIn('AlignViewToObject(previewCamera.transform)', source)
        self.assertIn('FrameSelected()', source)
        self.assertIn('EditorApplication.playModeStateChanged += OnPlayModeStateChanged', source)
        self.assertIn('EditorApplication.playModeStateChanged -= OnPlayModeStateChanged', source)

    def test_scene_preview_has_scene_view_orientation_and_distance_controls(self):
        source = (ROOT / "Assets/JASSIM/Editor/JASSIMScenePreviewWindow.cs").read_text(encoding="utf-8")
        self.assertIn('Slider("View Distance"', source)
        self.assertIn('GUILayout.Button("Top")', source)
        self.assertIn('GUILayout.Button("Front")', source)
        self.assertIn('GUILayout.Button("Right")', source)
        self.assertIn('GUILayout.Button("Focus Selected")', source)
        self.assertIn('view.LookAt(Selection.activeTransform.position', source)

    def test_scene_preview_discloses_edit_mode_runtime_change_behavior(self):
        source = (ROOT / "Assets/JASSIM/Editor/JASSIMScenePreviewWindow.cs").read_text(encoding="utf-8")
        self.assertIn('Runtime changes are discarded when Play Mode stops.', source)
        self.assertIn('State: Paused', source)
        self.assertIn('State: Playing', source)


if __name__ == "__main__":
    unittest.main()



class SceneTemplateBuilderSafetyTests(unittest.TestCase):
    def test_scene_builder_stages_replacement_before_discarding_previous_scene(self):
        source = (ROOT / "Assets/JASSIM/Runtime/Scenes/SceneTemplateBuilder.cs").read_text(encoding="utf-8")
        self.assertIn('new GameObject("JASSIM Generated Objects (Staging)")', source)
        self.assertIn("Transform previousRoot = generatedRoot;", source)
        self.assertIn("generatedRoot = candidateRoot;", source)
        self.assertLess(source.index("generatedRoot = candidateRoot;"),
                        source.index("DestroyGeneratedRoot(previousRoot, ownedMaterials);"))

    def test_scene_builder_preserves_previous_scene_when_generation_throws(self):
        source = (ROOT / "Assets/JASSIM/Runtime/Scenes/SceneTemplateBuilder.cs").read_text(encoding="utf-8")
        self.assertIn("catch (Exception exception)", source)
        self.assertIn("DestroyGeneratedRoot(candidateRoot, candidateMaterials);", source)
        self.assertIn("the previous scene was preserved", source)
        self.assertIn("return false;", source)

    def test_scene_builder_cleans_owned_materials_across_generated_hierarchy(self):
        source = (ROOT / "Assets/JASSIM/Runtime/Scenes/SceneTemplateBuilder.cs").read_text(encoding="utf-8")
        self.assertIn("candidateMaterials.Add(material)", source)
        self.assertIn("foreach (var material in materials)", source)
        self.assertIn("Destroy(material);", source)
        self.assertIn("Destroy(root.gameObject);", source)
        self.assertNotIn("renderer.sharedMaterials", source)
        self.assertIn("DestroyGeneratedRoot(previousRoot, ownedMaterials);", source)




class EditorSceneGenerationTransactionTests(unittest.TestCase):
    def test_scene_generation_builds_in_additive_scene_before_replacing_previous(self):
        source = (ROOT / "Assets/Editor/EngineJobEntrypoint.cs").read_text(encoding="utf-8")
        generation = source.split("private static void GenerateScene(", 1)[1].split(
            "private static void ValidateSpecs(", 1
        )[0]
        self.assertIn("Scene previousActiveScene = SceneManager.GetActiveScene();", generation)
        self.assertIn("NewSceneMode.Additive", generation)
        self.assertIn("SceneManager.SetActiveScene(candidateScene)", generation)
        self.assertLess(generation.index("SaveScene(job.project_id"),
                        generation.index("EditorSceneManager.CloseScene(loadedScene, true)"))

    def test_scene_generation_restores_previous_scene_when_candidate_fails(self):
        source = (ROOT / "Assets/Editor/EngineJobEntrypoint.cs").read_text(encoding="utf-8")
        generation = source.split("private static void GenerateScene(", 1)[1].split(
            "private static void ValidateSpecs(", 1
        )[0]
        self.assertIn("catch", generation)
        self.assertIn("EditorSceneManager.CloseScene(candidateScene, true)", generation)
        self.assertIn("SceneManager.SetActiveScene(previousActiveScene)", generation)
        self.assertIn("throw;", generation)

