#if UNITY_EDITOR
using System;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

namespace JASSIM.UnityEngine.Editor
{
    public sealed class JASSIMProjectWindow : EditorWindow
    {
        private const string CatalogPath = "Assets/JASSIM/Projects/ProjectCatalog.asset";
        private const string StarterScenePath = "Assets/JASSIM/Scenes/JASSIM_Starter.unity";

        [SerializeField] private string selectedProjectId = string.Empty;
        [SerializeField] private string projectName = "New Project";
        [SerializeField] private string projectTemplate = "Empty3D";
        private ProjectCatalog catalog;
        private Vector2 projectListScroll;

        [MenuItem("JASSIM/Projects/Project Manager")]
        public static void Open()
        {
            JASSIMProjectWindow window = GetWindow<JASSIMProjectWindow>("JASSIM Projects");
            window.minSize = new Vector2(420f, 360f);
            window.Show();
        }

        private void OnEnable()
        {
            LoadCatalog();
        }

        private void OnGUI()
        {
            EditorGUILayout.LabelField("JASSIM UNITY SUPER ENGINE", EditorStyles.boldLabel);
            EditorGUILayout.LabelField("Project Manager", EditorStyles.largeLabel);
            EditorGUILayout.Space(8f);

            if (catalog == null)
            {
                EditorGUILayout.HelpBox("Project catalog is unavailable. Create or reload it to continue.", MessageType.Warning);
                if (GUILayout.Button("Create / Load Project Catalog"))
                    LoadCatalog();
                return;
            }

            DrawProjectList();
            EditorGUILayout.Space(8f);
            DrawProjectEditor();
            EditorGUILayout.Space(8f);

            if (GUILayout.Button("Open Starter Scene"))
                OpenStarterScene();

            using (new EditorGUI.DisabledScope(string.IsNullOrEmpty(selectedProjectId)))
            {
                if (GUILayout.Button("Create / Open Selected Project Scene"))
                    CreateOrOpenProjectScene();
            }
        }

        private void DrawProjectList()
        {
            EditorGUILayout.LabelField("Projects (" + catalog.Projects.Count + ")", EditorStyles.boldLabel);
            projectListScroll = EditorGUILayout.BeginScrollView(projectListScroll, GUILayout.MinHeight(90f), GUILayout.MaxHeight(190f));

            foreach (EngineProject project in catalog.Projects)
            {
                if (project == null)
                    continue;

                string label = string.IsNullOrWhiteSpace(project.name) ? project.projectId : project.name;
                bool selected = string.Equals(project.projectId, selectedProjectId, StringComparison.OrdinalIgnoreCase);
                if (GUILayout.Toggle(selected, label + "  [" + project.template + "]", "Button") && !selected)
                {
                    selectedProjectId = project.projectId;
                    projectName = project.name ?? string.Empty;
                    projectTemplate = project.template ?? "Empty3D";
                    GUI.FocusControl(null);
                }
            }

            EditorGUILayout.EndScrollView();
        }

        private void DrawProjectEditor()
        {
            EditorGUILayout.LabelField("Project Details", EditorStyles.boldLabel);
            projectName = EditorGUILayout.TextField("Name", projectName);
            projectTemplate = EditorGUILayout.TextField("Template ID", projectTemplate);

            using (new EditorGUILayout.HorizontalScope())
            {
                using (new EditorGUI.DisabledScope(string.IsNullOrWhiteSpace(projectName) || string.IsNullOrWhiteSpace(projectTemplate)))
                {
                    if (GUILayout.Button("Create Project"))
                        CreateProject();
                }

                using (new EditorGUI.DisabledScope(string.IsNullOrEmpty(selectedProjectId)))
                {
                    if (GUILayout.Button("Save Changes"))
                        UpdateProject();

                    if (GUILayout.Button("Delete"))
                        DeleteProject();
                }
            }
        }

        private void CreateProject()
        {
            if (!EnsureCatalog())
                return;

            string now = DateTime.UtcNow.ToString("o");
            var project = new EngineProject
            {
                projectId = Guid.NewGuid().ToString("N"),
                name = projectName.Trim(),
                template = projectTemplate.Trim(),
                createdAt = now,
                updatedAt = now
            };

            Undo.RecordObject(catalog, "Create JASSIM Project");
            if (!catalog.TryAdd(project))
            {
                EditorUtility.DisplayDialog("JASSIM Projects", "The project could not be added. Check its ID and catalog.", "OK");
                return;
            }

            selectedProjectId = project.projectId;
            SaveCatalog();
            Repaint();
        }

        private void UpdateProject()
        {
            if (!EnsureCatalog())
                return;

            Undo.RecordObject(catalog, "Update JASSIM Project");
            if (!catalog.TryUpdate(selectedProjectId, projectName, projectTemplate, DateTime.UtcNow.ToString("o")))
            {
                EditorUtility.DisplayDialog("JASSIM Projects", "The project details are invalid or the project no longer exists.", "OK");
                return;
            }

            SaveCatalog();
            Repaint();
        }

        private void DeleteProject()
        {
            if (!EnsureCatalog() ||
                !EditorUtility.DisplayDialog("Delete Project", "Remove the selected project from the catalog? This does not delete external project files.", "Delete", "Cancel"))
                return;

            Undo.RecordObject(catalog, "Delete JASSIM Project");
            if (catalog.TryRemove(selectedProjectId, out EngineProject removed))
            {
                selectedProjectId = string.Empty;
                projectName = "New Project";
                projectTemplate = "Empty3D";
                SaveCatalog();
                Repaint();
            }
        }

        private void LoadCatalog()
        {
            catalog = AssetDatabase.LoadAssetAtPath<ProjectCatalog>(CatalogPath);
            if (catalog == null)
                EnsureCatalog();
        }

        private bool EnsureCatalog()
        {
            if (catalog != null)
                return true;

            EnsureFolder("Assets/JASSIM");
            EnsureFolder("Assets/JASSIM/Projects");
            catalog = AssetDatabase.LoadAssetAtPath<ProjectCatalog>(CatalogPath);
            if (catalog == null)
            {
                catalog = CreateInstance<ProjectCatalog>();
                AssetDatabase.CreateAsset(catalog, CatalogPath);
                AssetDatabase.SaveAssets();
                AssetDatabase.Refresh();
            }

            return catalog != null;
        }

        private static void EnsureFolder(string path)
        {
            if (AssetDatabase.IsValidFolder(path))
                return;

            int separator = path.LastIndexOf('/');
            string parent = path.Substring(0, separator);
            string folder = path.Substring(separator + 1);
            EnsureFolder(parent);
            AssetDatabase.CreateFolder(parent, folder);
        }

        private void SaveCatalog()
        {
            EditorUtility.SetDirty(catalog);
            AssetDatabase.SaveAssets();
        }

        private void CreateOrOpenProjectScene()
        {
            if (!EnsureCatalog() || !catalog.TryGet(selectedProjectId, out EngineProject project))
            {
                EditorUtility.DisplayDialog("JASSIM Projects", "Select a valid project first.", "OK");
                return;
            }

            if (!EngineValidation.IsValidId(project.projectId))
            {
                EditorUtility.DisplayDialog("JASSIM Projects", "The selected project ID is invalid.", "OK");
                return;
            }

            string projectFolder = "Assets/JASSIM/Projects/" + project.projectId;
            string scenesFolder = projectFolder + "/Scenes";
            EnsureFolder("Assets/JASSIM/Projects");
            EnsureFolder(projectFolder);
            EnsureFolder(projectFolder + "/Assets");
            EnsureFolder(projectFolder + "/Assets/Materials");
            EnsureFolder(projectFolder + "/Assets/Models");
            EnsureFolder(projectFolder + "/Assets/Textures");
            EnsureFolder(projectFolder + "/Scripts");
            EnsureFolder(projectFolder + "/Settings");
            EnsureFolder(scenesFolder);

            string scenePath = scenesFolder + "/Main.unity";
            if (AssetDatabase.LoadAssetAtPath<UnityEngine.SceneAsset>(scenePath) != null)
            {
                EditorSceneManager.OpenScene(scenePath, OpenSceneMode.Single);
                return;
            }

            var scene = EditorSceneManager.NewScene(NewSceneSetup.DefaultGameObjects, NewSceneMode.Single);
            scene.name = project.name + " - Main";
            var camera = Camera.main;
            Light sceneLight = UnityEngine.Object.FindObjectOfType<Light>();
            var bootstrapObject = new GameObject("JASSIM Scene Bootstrap");
            var bootstrap = bootstrapObject.AddComponent<SceneBootstrap>();
            var serializedBootstrap = new SerializedObject(bootstrap);
            serializedBootstrap.FindProperty("targetCamera").objectReferenceValue = camera;
            serializedBootstrap.FindProperty("keyLight").objectReferenceValue = sceneLight;
            serializedBootstrap.ApplyModifiedPropertiesWithoutUndo();

            if (!EditorSceneManager.SaveScene(scene, scenePath))
            {
                EditorUtility.DisplayDialog("JASSIM Projects", "The project scene could not be saved.", "OK");
                return;
            }

            AssetDatabase.SaveAssets();
            AssetDatabase.Refresh();
            EditorSceneManager.OpenScene(scenePath, OpenSceneMode.Single);
        }

        private static void OpenStarterScene()
        {
            if (!System.IO.File.Exists(StarterScenePath))
            {
                EditorUtility.DisplayDialog("JASSIM Projects", "Create the starter scene first using JASSIM / Create Starter Scene.", "OK");
                return;
            }

            EditorSceneManager.OpenScene(StarterScenePath, OpenSceneMode.Single);
        }
    }
}
#endif
