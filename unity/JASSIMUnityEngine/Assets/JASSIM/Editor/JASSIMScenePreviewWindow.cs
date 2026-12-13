#if UNITY_EDITOR
using UnityEditor;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace JASSIM.UnityEngine.Editor
{
    public sealed class JASSIMScenePreviewWindow : EditorWindow
    {
        private Camera previewCamera;
        private bool frameSelectionOnOpen = true;
        private float sceneViewDistance = 10f;
        private string status = "Preview controls Unity Editor Play Mode. Runtime changes are discarded when Play Mode stops.";

        [MenuItem("JASSIM/Scene Preview")]
        public static void Open()
        {
            var window = GetWindow<JASSIMScenePreviewWindow>("JASSIM Preview");
            window.minSize = new Vector2(360f, 300f);
            window.Show();
        }

        private void OnEnable()
        {
            EditorApplication.playModeStateChanged += OnPlayModeStateChanged;
            ResolveMainCamera();
        }

        private void OnDisable()
        {
            EditorApplication.playModeStateChanged -= OnPlayModeStateChanged;
        }

        private void OnGUI()
        {
            EditorGUILayout.LabelField("JASSIM LIVE SCENE PREVIEW", EditorStyles.boldLabel);
            EditorGUILayout.LabelField("Scene: " + SceneManager.GetActiveScene().name, EditorStyles.miniLabel);
            DrawPlayControls();
            EditorGUILayout.Space(8f);
            EditorGUILayout.LabelField("Camera & View", EditorStyles.boldLabel);
            previewCamera = (Camera)EditorGUILayout.ObjectField("Scene Camera", previewCamera, typeof(Camera), true);
            frameSelectionOnOpen = EditorGUILayout.Toggle("Frame Selection", frameSelectionOnOpen);
            DrawSceneViewControls();

            using (new EditorGUILayout.HorizontalScope())
            {
                if (GUILayout.Button("Find Main Camera")) ResolveMainCamera();
                using (new EditorGUI.DisabledScope(previewCamera == null))
                {
                    if (GUILayout.Button("Align Scene View to Camera"))
                    {
                        SceneView view = SceneView.lastActiveSceneView;
                        if (view != null)
                        {
                            view.AlignViewToObject(previewCamera.transform);
                            view.Repaint();
                            status = "Scene View aligned to " + previewCamera.name + ".";
                        }
                        else status = "Open a Scene View before aligning the camera.";
                    }
                }
            }

            if (GUILayout.Button("Frame Selected Object"))
            {
                SceneView view = SceneView.lastActiveSceneView;
                if (view != null && Selection.activeTransform != null)
                {
                    view.FrameSelected();
                    status = "Framed " + Selection.activeTransform.name + ".";
                }
                else status = "Select an object and ensure a Scene View is open.";
            }

            EditorGUILayout.Space(8f);
            EditorGUILayout.HelpBox(GetPlayStateText(), MessageType.Info);
            EditorGUILayout.HelpBox(status, MessageType.None);
        }

        private void DrawPlayControls()
        {
            using (new EditorGUILayout.HorizontalScope())
            {
                using (new EditorGUI.DisabledScope(EditorApplication.isPlayingOrWillChangePlaymode))
                {
                    if (GUILayout.Button("Play", GUILayout.Height(30f)))
                    {
                        if (frameSelectionOnOpen && SceneView.lastActiveSceneView != null)
                            SceneView.lastActiveSceneView.FrameSelected();
                        EditorApplication.isPlaying = true;
                    }
                }

                using (new EditorGUI.DisabledScope(!EditorApplication.isPlaying || EditorApplication.isPlayingOrWillChangePlaymode))
                {
                    if (GUILayout.Button(EditorApplication.isPaused ? "Resume" : "Pause", GUILayout.Height(30f)))
                        EditorApplication.isPaused = !EditorApplication.isPaused;
                    if (GUILayout.Button("Stop", GUILayout.Height(30f)))
                    {
                        EditorApplication.isPaused = false;
                        EditorApplication.isPlaying = false;
                    }
                }
            }
        }

        private void DrawSceneViewControls()
        {
            EditorGUILayout.LabelField("Scene View Navigation", EditorStyles.boldLabel);
            SceneView view = SceneView.lastActiveSceneView;
            sceneViewDistance = EditorGUILayout.Slider("View Distance", sceneViewDistance, 1f, 100f);
            using (new EditorGUI.DisabledScope(view == null))
            {
                using (new EditorGUILayout.HorizontalScope())
                {
                    if (GUILayout.Button("Top"))
                        SetSceneView(view, Quaternion.Euler(90f, 0f, 0f));
                    if (GUILayout.Button("Front"))
                        SetSceneView(view, Quaternion.identity);
                    if (GUILayout.Button("Right"))
                        SetSceneView(view, Quaternion.Euler(0f, 90f, 0f));
                    if (GUILayout.Button("Reset"))
                    {
                        view.rotation = Quaternion.Euler(30f, -30f, 0f);
                        view.size = sceneViewDistance;
                        view.Repaint();
                        status = "Scene View navigation reset.";
                    }
                }
                if (GUILayout.Button("Focus Selected"))
                {
                    if (Selection.activeTransform != null)
                    {
                        view.LookAt(Selection.activeTransform.position, view.rotation, sceneViewDistance);
                        status = "Focused " + Selection.activeTransform.name + ".";
                    }
                    else status = "Select an object before focusing the view.";
                }
            }
        }

        private void SetSceneView(SceneView view, Quaternion rotation)
        {
            if (view == null) return;
            view.rotation = rotation;
            view.size = sceneViewDistance;
            if (Selection.activeTransform != null)
                view.pivot = Selection.activeTransform.position;
            view.Repaint();
            status = "Scene View orientation updated.";
        }

        private string GetPlayStateText()
        {
            if (EditorApplication.isPlayingOrWillChangePlaymode && !EditorApplication.isPlaying)
                return "State: Entering Play Mode";
            if (!EditorApplication.isPlaying)
                return "State: Edit Mode";
            return EditorApplication.isPaused ? "State: Paused" : "State: Playing";
        }

        private void ResolveMainCamera()
        {
            previewCamera = Camera.main;
            if (previewCamera == null)
                status = "No Main Camera found in the active scene.";
            Repaint();
        }

        private void OnPlayModeStateChanged(PlayModeStateChange state)
        {
            status = "Play Mode transition: " + state + ".";
            Repaint();
        }

    }
}
#endif
