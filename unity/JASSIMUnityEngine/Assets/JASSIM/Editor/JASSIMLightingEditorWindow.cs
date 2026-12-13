#if UNITY_EDITOR
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace JASSIM.UnityEngine.Editor
{
    public sealed class JASSIMLightingEditorWindow : EditorWindow
    {
        private Light selectedLight;
        private LightType createType = LightType.Directional;
        private Color lightColor = Color.white;
        private float intensity = 1f;
        private float range = 10f;
        private float spotAngle = 30f;
        private LightShadows shadows = LightShadows.Soft;
        private bool valuesLoaded;
        private string status = "Create a light or select an existing Light component.";

        [MenuItem("JASSIM/Lighting Editor")]
        public static void Open()
        {
            var window = GetWindow<JASSIMLightingEditorWindow>("JASSIM Lighting");
            window.minSize = new Vector2(380f, 420f);
            window.Show();
        }

        private void OnGUI()
        {
            EditorGUILayout.LabelField("JASSIM LIGHTING EDITOR", EditorStyles.boldLabel);
            EditorGUILayout.LabelField("Scene: " + SceneManager.GetActiveScene().name, EditorStyles.miniLabel);
            createType = (LightType)EditorGUILayout.EnumPopup("New Light Type", createType);
            if (GUILayout.Button("Create Light in Scene"))
                CreateLight();

            EditorGUILayout.Space(8f);
            EditorGUI.BeginChangeCheck();
            selectedLight = (Light)EditorGUILayout.ObjectField(
                "Selected Light", selectedLight, typeof(Light), true);
            if (EditorGUI.EndChangeCheck())
                LoadSelectedValues();

            if (selectedLight == null)
            {
                EditorGUILayout.HelpBox("Assign a Light component or create one above.", MessageType.Info);
                EditorGUILayout.HelpBox(status, MessageType.None);
                return;
            }

            if (!valuesLoaded)
                LoadSelectedValues();

            EditorGUI.BeginChangeCheck();
            lightColor = EditorGUILayout.ColorField("Color", lightColor);
            intensity = EditorGUILayout.Slider("Intensity", intensity, 0f, 8f);
            if (selectedLight.type != LightType.Directional)
                range = EditorGUILayout.Slider("Range", range, 0.1f, 100f);
            if (selectedLight.type == LightType.Spot)
                spotAngle = EditorGUILayout.Slider("Spot Angle", spotAngle, 1f, 179f);
            shadows = (LightShadows)EditorGUILayout.EnumPopup("Shadows", shadows);
            bool changed = EditorGUI.EndChangeCheck();

            if (GUILayout.Button("Apply Lighting Settings"))
                ApplySettings();
            if (changed)
                status = "Values changed. Press Apply Lighting Settings to save them.";
            EditorGUILayout.HelpBox(status, MessageType.None);
        }

        private void CreateLight()
        {
            var go = new GameObject("JASSIM " + createType + " Light");
            Undo.RegisterCreatedObjectUndo(go, "Create JASSIM Light");
            var light = Undo.AddComponent<Light>(go);
            light.type = createType;
            if (createType == LightType.Directional)
                go.transform.rotation = Quaternion.Euler(50f, -30f, 0f);
            else
                go.transform.position = SceneView.lastActiveSceneView != null
                    ? SceneView.lastActiveSceneView.pivot + Vector3.up * 2f
                    : Vector3.up * 2f;
            selectedLight = light;
            Selection.activeGameObject = go;
            LoadSelectedValues();
            MarkSceneDirty();
            status = "Created " + go.name + ".";
        }

        private void LoadSelectedValues()
        {
            valuesLoaded = selectedLight != null;
            if (!valuesLoaded) return;
            lightColor = selectedLight.color;
            intensity = selectedLight.intensity;
            range = selectedLight.range;
            spotAngle = selectedLight.spotAngle;
            shadows = selectedLight.shadows;
            Repaint();
        }

        private void ApplySettings()
        {
            if (selectedLight == null) return;
            Undo.RecordObject(selectedLight, "Edit JASSIM Lighting");
            selectedLight.color = lightColor;
            selectedLight.intensity = intensity;
            if (selectedLight.type != LightType.Directional)
                selectedLight.range = range;
            if (selectedLight.type == LightType.Spot)
                selectedLight.spotAngle = spotAngle;
            selectedLight.shadows = shadows;
            EditorUtility.SetDirty(selectedLight);
            MarkSceneDirty();
            status = "Lighting settings applied to " + selectedLight.name + ".";
        }

        private static void MarkSceneDirty()
        {
            if (!Application.isPlaying)
                EditorSceneManager.MarkSceneDirty(SceneManager.GetActiveScene());
        }
    }
}
#endif
