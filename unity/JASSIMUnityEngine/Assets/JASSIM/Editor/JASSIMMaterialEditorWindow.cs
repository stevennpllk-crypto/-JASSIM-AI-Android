#if UNITY_EDITOR
using System;
using System.IO;
using UnityEditor;
using UnityEngine;

namespace JASSIM.UnityEngine.Editor
{
    public sealed class JASSIMMaterialEditorWindow : EditorWindow
    {
        private const string CatalogPath = "Assets/JASSIM/Projects/ProjectCatalog.asset";
        private ProjectCatalog catalog;
        private int projectIndex;
        private Renderer targetRenderer;
        private Material material;
        private Color baseColor = Color.white;
        private float metallic;
        private float smoothness = 0.5f;
        private string status = "Select a project and a Renderer to create or edit a material.";

        [MenuItem("JASSIM/Material Editor")]
        public static void Open()
        {
            var window = GetWindow<JASSIMMaterialEditorWindow>("JASSIM Materials");
            window.minSize = new Vector2(420f, 360f);
            window.Show();
        }

        private void OnEnable()
        {
            LoadCatalog();
        }

        private void OnGUI()
        {
            EditorGUILayout.LabelField("JASSIM MATERIAL EDITOR", EditorStyles.boldLabel);
            if (catalog == null || catalog.Projects == null || catalog.Projects.Count == 0)
            {
                EditorGUILayout.HelpBox("Create a project first in JASSIM / Projects / Project Manager.", MessageType.Info);
                if (GUILayout.Button("Reload Catalog")) LoadCatalog();
                return;
            }

            string[] labels = new string[catalog.Projects.Count];
            for (int i = 0; i < labels.Length; i++)
            {
                EngineProject p = catalog.Projects[i];
                labels[i] = p == null ? "(Invalid project)" :
                    (string.IsNullOrWhiteSpace(p.name) ? p.projectId : p.name);
            }
            projectIndex = Mathf.Clamp(projectIndex, 0, labels.Length - 1);
            projectIndex = EditorGUILayout.Popup("Project", projectIndex, labels);

            targetRenderer = (Renderer)EditorGUILayout.ObjectField(
                "Target Renderer", targetRenderer, typeof(Renderer), true);
            material = (Material)EditorGUILayout.ObjectField(
                "Material", material, typeof(Material), false);

            if (material != null)
                ReadMaterial(material);

            EditorGUI.BeginChangeCheck();
            baseColor = EditorGUILayout.ColorField("Base Color", baseColor);
            metallic = EditorGUILayout.Slider("Metallic", metallic, 0f, 1f);
            smoothness = EditorGUILayout.Slider("Smoothness", smoothness, 0f, 1f);
            bool changed = EditorGUI.EndChangeCheck();

            using (new EditorGUILayout.HorizontalScope())
            {
                if (GUILayout.Button("Create Project Material"))
                    CreateProjectMaterial();
                using (new EditorGUI.DisabledScope(material == null))
                {
                    if (GUILayout.Button("Apply Changes") || changed && Event.current.type == EventType.MouseUp)
                        ApplyMaterialChanges();
                }
            }

            using (new EditorGUI.DisabledScope(material == null || targetRenderer == null))
            {
                if (GUILayout.Button("Assign to Renderer"))
                    AssignMaterial();
            }

            EditorGUILayout.HelpBox(status, MessageType.None);
        }

        private void LoadCatalog()
        {
            catalog = AssetDatabase.LoadAssetAtPath<ProjectCatalog>(CatalogPath);
            Repaint();
        }

        private void CreateProjectMaterial()
        {
            EngineProject project = catalog.Projects[projectIndex];
            if (project == null || !EngineValidation.IsValidId(project.projectId))
            {
                status = "The selected project is invalid.";
                return;
            }

            string root = "Assets/JASSIM/Projects/" + project.projectId + "/Assets/Materials";
            EnsureFolder(root);
            string path = AssetDatabase.GenerateUniqueAssetPath(root + "/JASSIM_Material.mat");
            Shader shader = Shader.Find("Standard");
            if (shader == null) shader = Shader.Find("Universal Render Pipeline/Lit");
            if (shader == null)
            {
                status = "No supported Standard or URP Lit shader is available in this project.";
                return;
            }

            var created = new Material(shader);
            AssetDatabase.CreateAsset(created, path);
            AssetDatabase.SaveAssets();
            material = created;
            ApplyMaterialValues(material);
            EditorUtility.SetDirty(material);
            AssetDatabase.SaveAssets();
            status = "Created " + path;
            EditorGUIUtility.PingObject(material);
        }

        private void ReadMaterial(Material value)
        {
            if (value.HasProperty("_BaseColor"))
                baseColor = value.GetColor("_BaseColor");
            else if (value.HasProperty("_Color"))
                baseColor = value.GetColor("_Color");
            if (value.HasProperty("_Metallic")) metallic = value.GetFloat("_Metallic");
            if (value.HasProperty("_Smoothness")) smoothness = value.GetFloat("_Smoothness");
        }

        private void ApplyMaterialChanges()
        {
            if (material == null) return;
            Undo.RecordObject(material, "Edit JASSIM Material");
            ApplyMaterialValues(material);
            EditorUtility.SetDirty(material);
            AssetDatabase.SaveAssets();
            status = "Material properties saved.";
        }

        private void ApplyMaterialValues(Material value)
        {
            if (value.HasProperty("_BaseColor")) value.SetColor("_BaseColor", baseColor);
            if (value.HasProperty("_Color")) value.SetColor("_Color", baseColor);
            if (value.HasProperty("_Metallic")) value.SetFloat("_Metallic", metallic);
            if (value.HasProperty("_Smoothness")) value.SetFloat("_Smoothness", smoothness);
        }

        private void AssignMaterial()
        {
            if (targetRenderer == null || material == null) return;
            Undo.RecordObject(targetRenderer, "Assign JASSIM Material");
            targetRenderer.sharedMaterial = material;
            EditorUtility.SetDirty(targetRenderer);
            status = "Material assigned to " + targetRenderer.name + ".";
        }

        private static void EnsureFolder(string path)
        {
            if (AssetDatabase.IsValidFolder(path)) return;
            int separator = path.LastIndexOf('/');
            string parent = path.Substring(0, separator);
            string name = path.Substring(separator + 1);
            EnsureFolder(parent);
            if (!AssetDatabase.IsValidFolder(path)) AssetDatabase.CreateFolder(parent, name);
        }
    }
}
#endif
