#if UNITY_EDITOR
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace JASSIM.UnityEngine.Editor
{
    public sealed class JASSIMSceneEditorWindow : EditorWindow
    {
        private Vector2 hierarchyScroll;
        private Vector2 inspectorScroll;
        private GameObject selected;

        [MenuItem("JASSIM/Scene Editor")]
        public static void Open()
        {
            var window = GetWindow<JASSIMSceneEditorWindow>("JASSIM Scene");
            window.minSize = new Vector2(620f, 420f);
            window.Show();
        }

        private void OnGUI()
        {
            EditorGUILayout.LabelField("JASSIM SCENE EDITOR", EditorStyles.boldLabel);
            EditorGUILayout.LabelField(SceneManager.GetActiveScene().name, EditorStyles.miniLabel);
            DrawCreateToolbar();
            EditorGUILayout.LabelField(statusBar, EditorStyles.miniLabel);
            if (Selection.activeGameObject != null && Selection.activeGameObject != selected)
                selected = Selection.activeGameObject;
            EditorGUILayout.Space(6f);
            using (new EditorGUILayout.HorizontalScope())
            {
                DrawHierarchy();
                DrawInspector();
            }
        }

        private void DrawCreateToolbar()
        {
            using (new EditorGUILayout.HorizontalScope(EditorStyles.toolbar))
            {
                if (GUILayout.Button("Cube", EditorStyles.toolbarButton)) CreatePrimitive(PrimitiveType.Cube);
                if (GUILayout.Button("Sphere", EditorStyles.toolbarButton)) CreatePrimitive(PrimitiveType.Sphere);
                if (GUILayout.Button("Capsule", EditorStyles.toolbarButton)) CreatePrimitive(PrimitiveType.Capsule);
                if (GUILayout.Button("Cylinder", EditorStyles.toolbarButton)) CreatePrimitive(PrimitiveType.Cylinder);
                if (GUILayout.Button("Plane", EditorStyles.toolbarButton)) CreatePrimitive(PrimitiveType.Plane);
                if (GUILayout.Button("Move", EditorStyles.toolbarButton)) SetTransformTool(Tool.Move);
                if (GUILayout.Button("Rotate", EditorStyles.toolbarButton)) SetTransformTool(Tool.Rotate);
                if (GUILayout.Button("Scale", EditorStyles.toolbarButton)) SetTransformTool(Tool.Scale);
                if (GUILayout.Button("Universal", EditorStyles.toolbarButton)) SetTransformTool(Tool.Rect);
                if (GUILayout.Button("Local/Global", EditorStyles.toolbarButton))
                    Tools.pivotRotation = Tools.pivotRotation == PivotRotation.Local ? PivotRotation.Global : PivotRotation.Local;
                if (GUILayout.Button("Refresh", EditorStyles.toolbarButton)) Repaint();
            }
        }

        private void DrawHierarchy()
        {
            using (new EditorGUILayout.VerticalScope(GUILayout.Width(position.width * 0.42f)))
            {
                EditorGUILayout.LabelField("Hierarchy", EditorStyles.boldLabel);
                hierarchyScroll = EditorGUILayout.BeginScrollView(hierarchyScroll);
                foreach (GameObject root in SceneManager.GetActiveScene().GetRootGameObjects())
                    DrawObjectTree(root, 0);
                EditorGUILayout.EndScrollView();
            }
        }

        private void DrawObjectTree(GameObject item, int depth)
        {
            if (item == null) return;
            using (new EditorGUILayout.HorizontalScope())
            {
                GUILayout.Space(depth * 12f);
                bool isSelected = selected == item;
                if (GUILayout.Toggle(isSelected, item.name, "Button") && !isSelected)
                    SelectObject(item);
            }
            for (int i = 0; i < item.transform.childCount; i++)
                DrawObjectTree(item.transform.GetChild(i).gameObject, depth + 1);
        }

        private void DrawInspector()
        {
            using (new EditorGUILayout.VerticalScope())
            {
                EditorGUILayout.LabelField("Inspector", EditorStyles.boldLabel);
                inspectorScroll = EditorGUILayout.BeginScrollView(inspectorScroll);
                if (selected == null)
                {
                    EditorGUILayout.HelpBox("Select an object in the hierarchy.", MessageType.Info);
                    EditorGUILayout.EndScrollView();
                    return;
                }

                EditorGUI.BeginChangeCheck();
                string newName = EditorGUILayout.TextField("Name", selected.name);
                Vector3 positionValue = EditorGUILayout.Vector3Field("Position", selected.transform.localPosition);
                Vector3 rotationValue = EditorGUILayout.Vector3Field("Rotation", selected.transform.localEulerAngles);
                Vector3 scaleValue = EditorGUILayout.Vector3Field("Scale", selected.transform.localScale);
                if (EditorGUI.EndChangeCheck())
                {
                    Undo.RecordObject(selected.transform, "Edit JASSIM Transform");
                    Undo.RecordObject(selected, "Rename JASSIM Object");
                    selected.name = newName;
                    selected.transform.localPosition = positionValue;
                    selected.transform.localEulerAngles = rotationValue;
                    selected.transform.localScale = scaleValue;
                    EditorUtility.SetDirty(selected);
                    EditorUtility.SetDirty(selected.transform);
                    MarkSceneDirty();
                }

                EditorGUILayout.Space(8f);
                using (new EditorGUILayout.HorizontalScope())
                {
                    if (GUILayout.Button("Focus"))
                    {
                        Selection.activeGameObject = selected;
                        SceneView.lastActiveSceneView?.FrameSelected();
                    }
                    if (GUILayout.Button("Delete"))
                    {
                        if (EditorUtility.DisplayDialog("Delete Object", "Delete " + selected.name + " from this scene?", "Delete", "Cancel"))
                        {
                            Undo.DestroyObjectImmediate(selected);
                            selected = null;
                            MarkSceneDirty();
                        }
                    }
                }
                EditorGUILayout.EndScrollView();
            }
        }

        private void CreatePrimitive(PrimitiveType type)
        {
            GameObject created = GameObject.CreatePrimitive(type);
            created.name = "JASSIM " + type;
            Undo.RegisterCreatedObjectUndo(created, "Create JASSIM " + type);
            if (selected != null)
                created.transform.position = selected.transform.position + Vector3.right * 2f;
            SelectObject(created);
            MarkSceneDirty();
        }

        private void SetTransformTool(Tool tool)
        {
            if (selected != null)
                Selection.activeGameObject = selected;
            Tools.current = tool;
            SceneView.lastActiveSceneView?.Repaint();
            statusBar = "Transform tool: " + tool;
        }

        private string statusBar = "Select an object and choose a transform tool.";

        private void SelectObject(GameObject item)
        {
            selected = item;
            Selection.activeGameObject = item;
            Repaint();
        }

        private static void MarkSceneDirty()
        {
            if (!Application.isPlaying)
                EditorSceneManager.MarkSceneDirty(SceneManager.GetActiveScene());
        }
    }
}
#endif
