#if UNITY_EDITOR
using System;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEngine;
using UnityEditor.SceneManagement;
using UnityEngine.SceneManagement;
using Jassim.Runtime.Assets;

namespace JASSIM.UnityEngine.Editor
{
    public sealed class JASSIMAssetBrowserWindow : EditorWindow
    {
        private const string CatalogPath = "Assets/JASSIM/Projects/ProjectCatalog.asset";
        private ProjectCatalog catalog;
        private int selectedProjectIndex;
        private int selectedCategory;
        private Vector2 scroll;
        private string status = "Select a project to browse its assets.";

        private static readonly string[] Categories = { "Models", "Materials", "Textures" };
        private static readonly string[][] Extensions =
        {
            new[] { ".fbx", ".obj", ".glb" },
            new[] { ".mat" },
            new[] { ".png", ".jpg", ".jpeg", ".tga", ".psd", ".tif", ".tiff", ".exr", ".hdr" }
        };

        [MenuItem("JASSIM/Asset Browser")]
        public static void Open()
        {
            var window = GetWindow<JASSIMAssetBrowserWindow>("JASSIM Assets");
            window.minSize = new Vector2(520f, 360f);
            window.Show();
        }

        private void OnEnable()
        {
            LoadCatalog();
        }

        private void OnGUI()
        {
            EditorGUILayout.LabelField("JASSIM ASSET BROWSER", EditorStyles.boldLabel);
            EditorGUILayout.Space(6f);
            if (catalog == null || catalog.Projects == null || catalog.Projects.Count == 0)
            {
                EditorGUILayout.HelpBox("No projects are available. Create a project in JASSIM / Projects / Project Manager first.", MessageType.Info);
                if (GUILayout.Button("Reload Catalog")) LoadCatalog();
                return;
            }

            selectedProjectIndex = Mathf.Clamp(selectedProjectIndex, 0, catalog.Projects.Count - 1);
            string[] projectLabels = catalog.Projects
                .Where(p => p != null)
                .Select(p => string.IsNullOrWhiteSpace(p.name) ? p.projectId : p.name)
                .ToArray();
            if (projectLabels.Length == 0)
            {
                EditorGUILayout.HelpBox("The project catalog contains no valid entries.", MessageType.Warning);
                return;
            }
            selectedProjectIndex = Mathf.Clamp(selectedProjectIndex, 0, projectLabels.Length - 1);
            selectedProjectIndex = EditorGUILayout.Popup("Project", selectedProjectIndex, projectLabels);
            selectedCategory = GUILayout.Toolbar(selectedCategory, Categories);

            EngineProject project = catalog.Projects.Where(p => p != null).ElementAt(selectedProjectIndex);
            if (project == null || !EngineValidation.IsValidId(project.projectId))
            {
                EditorGUILayout.HelpBox("The selected project ID is invalid.", MessageType.Error);
                return;
            }

            string folder = GetCategoryFolder(project.projectId, selectedCategory);
            EnsureFolder(folder);
            using (new EditorGUILayout.HorizontalScope())
            {
                if (GUILayout.Button("Import " + Categories[selectedCategory], GUILayout.Height(28f)))
                    ImportAsset(folder, selectedCategory);
                if (GUILayout.Button("Refresh", GUILayout.Width(90f), GUILayout.Height(28f)))
                    AssetDatabase.Refresh();
                if (GUILayout.Button("Open Folder", GUILayout.Width(100f), GUILayout.Height(28f)))
                    EditorUtility.RevealInFinder(Path.GetFullPath(folder));
            }

            EditorGUILayout.HelpBox(status, MessageType.None);
            string[] guids = AssetDatabase.FindAssets("", new[] { folder });
            scroll = EditorGUILayout.BeginScrollView(scroll);
            if (guids.Length == 0)
                EditorGUILayout.HelpBox("This folder is empty. Use Import to add supported files.", MessageType.Info);

            foreach (string guid in guids)
            {
                string assetPath = AssetDatabase.GUIDToAssetPath(guid);
                UnityEngine.Object asset = AssetDatabase.LoadMainAssetAtPath(assetPath);
                if (asset == null) continue;
                using (new EditorGUILayout.HorizontalScope("box"))
                {
                    EditorGUILayout.ObjectField(asset, typeof(UnityEngine.Object), false);
                    if (GUILayout.Button("Select", GUILayout.Width(64f)))
                    {
                        Selection.activeObject = asset;
                        EditorGUIUtility.PingObject(asset);
                    }
                    if (GUILayout.Button("Show", GUILayout.Width(64f)))
                        EditorUtility.RevealInFinder(Path.GetFullPath(assetPath));
                    if (string.Equals(Path.GetExtension(assetPath), ".glb", StringComparison.OrdinalIgnoreCase) &&
                        GUILayout.Button("Add GLB to Scene", GUILayout.Width(118f)))
                        AddGlbToScene(assetPath, project.projectId);
                }
            }
            EditorGUILayout.EndScrollView();
        }

        private static void AddGlbToScene(string assetPath, string projectId)
        {
            if (!EngineValidation.IsValidId(projectId) ||
                !assetPath.StartsWith("Assets/JASSIM/Projects/" + projectId + "/", StringComparison.Ordinal))
            {
                EditorUtility.DisplayDialog("JASSIM Assets", "The selected GLB does not belong to the active project.", "OK");
                return;
            }

            string activeScenePath = SceneManager.GetActiveScene().path;
            string expectedScenePrefix = "Assets/JASSIM/Projects/" + projectId + "/Scenes/";
            if (string.IsNullOrEmpty(activeScenePath) ||
                !activeScenePath.StartsWith(expectedScenePrefix, StringComparison.Ordinal))
            {
                EditorUtility.DisplayDialog(
                    "JASSIM Assets",
                    "Open this project's scene from Project Manager before adding its GLB model.",
                    "OK");
                return;
            }

            const string streamingRoot = "Assets/StreamingAssets";
            EnsureFolder(streamingRoot);
            EnsureFolder(streamingRoot + "/JASSIM");
            EnsureFolder(streamingRoot + "/JASSIM/Projects");
            EnsureFolder(streamingRoot + "/JASSIM/Projects/" + projectId);
            EnsureFolder(streamingRoot + "/JASSIM/Projects/" + projectId + "/Models");

            string fileName = Path.GetFileName(assetPath);
            string targetPath = streamingRoot + "/JASSIM/Projects/" + projectId + "/Models/" + fileName;
            if (AssetDatabase.LoadAssetAtPath<UnityEngine.Object>(targetPath) != null)
            {
                string name = Path.GetFileNameWithoutExtension(fileName);
                targetPath = streamingRoot + "/JASSIM/Projects/" + projectId + "/Models/" +
                    name + "_" + Guid.NewGuid().ToString("N").Substring(0, 8) + ".glb";
            }

            if (!AssetDatabase.CopyAsset(assetPath, targetPath))
            {
                EditorUtility.DisplayDialog("JASSIM Assets", "Could not package the GLB into StreamingAssets.", "OK");
                return;
            }

            var instance = new GameObject("JASSIM GLB - " + Path.GetFileNameWithoutExtension(fileName));
            var loader = instance.AddComponent<GlbRuntimeLoader>();
            var serialized = new SerializedObject(loader);
            SerializedProperty sourceProperty = serialized.FindProperty("sourceUri");
            SerializedProperty loadProperty = serialized.FindProperty("loadOnStart");
            if (sourceProperty == null || loadProperty == null)
            {
                DestroyImmediate(instance);
                AssetDatabase.DeleteAsset(targetPath);
                EditorUtility.DisplayDialog("JASSIM Assets", "The GLB runtime loader is missing required settings.", "OK");
                return;
            }

            sourceProperty.stringValue =
                "streamingassets://JASSIM/Projects/" + projectId + "/Models/" + Path.GetFileName(targetPath);
            loadProperty.boolValue = true;
            serialized.ApplyModifiedPropertiesWithoutUndo();
            Undo.RegisterCreatedObjectUndo(instance, "Add JASSIM GLB to Scene");
            EditorSceneManager.MarkSceneDirty(SceneManager.GetActiveScene());
            Selection.activeGameObject = instance;
            EditorGUIUtility.PingObject(instance);
            AssetDatabase.Refresh();
        }

        private void LoadCatalog()
        {
            catalog = AssetDatabase.LoadAssetAtPath<ProjectCatalog>(CatalogPath);
            if (catalog == null)
                status = "Project catalog not found. Create it from Project Manager.";
            Repaint();
        }

        private static string GetCategoryFolder(string projectId, int category)
        {
            return "Assets/JASSIM/Projects/" + projectId + "/Assets/" + Categories[Mathf.Clamp(category, 0, Categories.Length - 1)];
        }

        private static void EnsureFolder(string path)
        {
            if (AssetDatabase.IsValidFolder(path)) return;
            int separator = path.LastIndexOf('/');
            string parent = path.Substring(0, separator);
            string name = path.Substring(separator + 1);
            EnsureFolder(parent);
            if (!AssetDatabase.IsValidFolder(path))
                AssetDatabase.CreateFolder(parent, name);
        }

        private static void ImportAsset(string destinationFolder, int category)
        {
            string source = EditorUtility.OpenFilePanel("Import " + Categories[category], "", "");
            if (string.IsNullOrEmpty(source)) return;

            string extension = Path.GetExtension(source).ToLowerInvariant();
            if (!Extensions[category].Contains(extension))
            {
                EditorUtility.DisplayDialog("Unsupported File", "This file type is not supported in the selected asset category.", "OK");
                return;
            }

            string fileName = Path.GetFileName(source);
            string destination = destinationFolder + "/" + fileName;
            if (File.Exists(destination))
            {
                string name = Path.GetFileNameWithoutExtension(fileName);
                string ext = Path.GetExtension(fileName);
                destination = destinationFolder + "/" + name + "_" + Guid.NewGuid().ToString("N").Substring(0, 8) + ext;
            }

            try
            {
                FileUtil.CopyFileOrDirectory(source, destination);
                AssetDatabase.ImportAsset(destination, ImportAssetOptions.ForceUpdate);
                AssetDatabase.Refresh();
            }
            catch (Exception exception)
            {
                Debug.LogException(exception);
                EditorUtility.DisplayDialog("Import Failed", exception.Message, "OK");
            }
        }
    }
}
#endif
