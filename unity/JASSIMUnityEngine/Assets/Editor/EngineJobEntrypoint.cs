#if UNITY_EDITOR
using System;
using System.Collections.Generic;
using System.IO;
using Jassim.Runtime.Assets;
using UnityEditor;
using UnityEditor.Build.Reporting;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace Jassim.Editor
{
    [Serializable]
    internal sealed class EngineJobEnvelope
    {
        public string job_id;
        public string project_id;
        public string operation;
        public Payload payload;

        [Serializable]
        internal sealed class Payload
        {
            public string scene_name;
            public string target;
            public PrimitiveSpec[] objects;
            public ModelSpec[] models;
        }

        [Serializable]
        internal sealed class PrimitiveSpec
        {
            public string type;
            public string name;
            public string color_hex = "#B8C7E0";
            public float x, y, z;
            public float rotation_x, rotation_y, rotation_z;
            public float scale = 1f;
            public bool physics_enabled;
            public bool use_gravity = true;
            public bool is_kinematic;
            public float mass = 1f;
        }

        [Serializable]
        internal sealed class ModelSpec
        {
            public string name;
            public string uri;
            public float x, y, z;
            public float rotation_x, rotation_y, rotation_z;
            public float scale = 1f;
        }
    }

    public static class EngineJobEntrypoint
    {
        private const int MaxObjects = 128;
        private const int MaxModels = 32;
        private const float MaxCoordinate = 1000f;
        private const float MaxScale = 100f;

        public static void Run()
        {
            try
            {
                string raw = Environment.GetEnvironmentVariable("JASSIM_ENGINE_JOB_JSON");
                if (string.IsNullOrEmpty(raw))
                    throw new InvalidOperationException("Missing JASSIM_ENGINE_JOB_JSON.");

                EngineJobEnvelope job = JsonUtility.FromJson<EngineJobEnvelope>(raw);
                if (job == null || string.IsNullOrEmpty(job.job_id))
                    throw new InvalidOperationException("Invalid engine job envelope.");
                if ((job.operation == "project.create" || job.operation == "scene.generate" ||
                     job.operation == "build.android") && !IsValidProjectId(job.project_id))
                    throw new InvalidOperationException("A valid project_id is required for this operation.");

                switch (job.operation)
                {
                    case "project.create": CreateStarterScene(job); break;
                    case "scene.generate": GenerateScene(job); break;
                    case "project.validate": ValidateProject(); break;
                    case "build.android": BuildAndroid(job); break;
                    default: throw new InvalidOperationException("Unsupported engine operation.");
                }
                Debug.Log("JASSIM_ENGINE_JOB_SUCCEEDED:" + job.job_id);
            }
            catch (Exception exception)
            {
                Debug.LogException(exception);
                EditorApplication.Exit(1);
            }
        }

        private static void CreateStarterScene(EngineJobEnvelope job)
        {
            EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
            CreateCamera(Vector3.zero, 8f);
            CreateDirectionalLight();
            GameObject floor = GameObject.CreatePrimitive(PrimitiveType.Plane);
            floor.name = "Ground";
            floor.transform.localScale = Vector3.one * 4f;
            ApplyMaterial(floor, "#66758A");
            SaveScene(job.project_id, job.payload != null ? job.payload.scene_name : null);
        }

        private static void GenerateScene(EngineJobEnvelope job)
        {
            EngineJobEnvelope.Payload payload = job.payload;
            EngineJobEnvelope.PrimitiveSpec[] specs = payload != null && payload.objects != null
                ? payload.objects : Array.Empty<EngineJobEnvelope.PrimitiveSpec>();
            EngineJobEnvelope.ModelSpec[] models = payload != null && payload.models != null
                ? payload.models : Array.Empty<EngineJobEnvelope.ModelSpec>();
            ValidateSpecs(specs, models);

            // Generate into an additive scene. Keep the current scene loaded until
            // the candidate has been fully populated and saved successfully.
            Scene previousActiveScene = SceneManager.GetActiveScene();
            Scene candidateScene = EditorSceneManager.NewScene(
                NewSceneSetup.EmptyScene, NewSceneMode.Additive);
            try
            {
                if (!SceneManager.SetActiveScene(candidateScene))
                    throw new InvalidOperationException("Could not activate the generated scene.");

                Vector3 minimum = new Vector3(float.MaxValue, float.MaxValue, float.MaxValue);
                Vector3 maximum = new Vector3(float.MinValue, float.MinValue, float.MinValue);

                for (int i = 0; i < specs.Length; i++)
                {
                    EngineJobEnvelope.PrimitiveSpec item = specs[i];
                    PrimitiveType type = (PrimitiveType)Enum.Parse(typeof(PrimitiveType), item.type, true);
                    GameObject created = GameObject.CreatePrimitive(type);
                    created.name = string.IsNullOrWhiteSpace(item.name)
                        ? type + "_" + i : item.name.Substring(0, Mathf.Min(item.name.Length, 80));
                    created.transform.position = new Vector3(item.x, item.y, item.z);
                    created.transform.eulerAngles = new Vector3(item.rotation_x, item.rotation_y, item.rotation_z);
                    created.transform.localScale = Vector3.one * item.scale;
                    ApplyMaterial(created, item.color_hex);
                    if (item.physics_enabled)
                    {
                        Collider primitiveCollider = created.GetComponent<Collider>();
                        if (primitiveCollider == null)
                            throw new InvalidOperationException("Physics requires a collider on object " + i);
                        Rigidbody body = created.AddComponent<Rigidbody>();
                        body.mass = item.mass;
                        body.useGravity = item.use_gravity;
                        body.isKinematic = item.is_kinematic;
                        body.interpolation = RigidbodyInterpolation.Interpolate;
                        body.collisionDetectionMode = CollisionDetectionMode.ContinuousDynamic;
                    }
                    IncludeBounds(created.transform.position, item.scale, ref minimum, ref maximum);
                }

                for (int i = 0; i < models.Length; i++)
                {
                    EngineJobEnvelope.ModelSpec item = models[i];
                    GameObject anchor = new GameObject(string.IsNullOrWhiteSpace(item.name)
                        ? "GLB_Model_" + i : item.name.Substring(0, Mathf.Min(item.name.Length, 80)));
                    anchor.transform.position = new Vector3(item.x, item.y, item.z);
                    anchor.transform.eulerAngles = new Vector3(item.rotation_x, item.rotation_y, item.rotation_z);
                    anchor.transform.localScale = Vector3.one * item.scale;

                    GlbRuntimeLoader loader = anchor.AddComponent<GlbRuntimeLoader>();
                    SerializedObject serializedLoader = new SerializedObject(loader);
                    serializedLoader.FindProperty("sourceUri").stringValue = item.uri;
                    serializedLoader.FindProperty("loadOnStart").boolValue = true;
                    serializedLoader.ApplyModifiedPropertiesWithoutUndo();
                    IncludeBounds(anchor.transform.position, item.scale, ref minimum, ref maximum);
                }

                int total = specs.Length + models.Length;
                Vector3 center = total == 0 ? Vector3.zero : (minimum + maximum) * 0.5f;
                float radius = total == 0 ? 5f : Mathf.Max(5f, (maximum - minimum).magnitude * 0.75f);
                CreateCamera(center, radius);
                CreateDirectionalLight();
                SaveScene(job.project_id, payload != null ? payload.scene_name : null);
            }
            catch
            {
                if (candidateScene.IsValid() && candidateScene.isLoaded)
                    EditorSceneManager.CloseScene(candidateScene, true);
                if (previousActiveScene.IsValid() && previousActiveScene.isLoaded)
                    SceneManager.SetActiveScene(previousActiveScene);
                throw;
            }

            // The saved candidate is now authoritative; only now discard the
            // previously loaded scenes from this batch-mode editor session.
            for (int i = SceneManager.sceneCount - 1; i >= 0; i--)
            {
                Scene loadedScene = SceneManager.GetSceneAt(i);
                if (loadedScene.IsValid() && loadedScene.isLoaded && loadedScene != candidateScene)
                    EditorSceneManager.CloseScene(loadedScene, true);
            }
            SceneManager.SetActiveScene(candidateScene);
            Debug.Log("JASSIM_SCENE_CONTENT: primitives=" + specs.Length + ", glb_models=" + models.Length);
        }

        private static void ValidateSpecs(EngineJobEnvelope.PrimitiveSpec[] specs, EngineJobEnvelope.ModelSpec[] models)
        {
            if (specs.Length + models.Length == 0 || specs.Length > MaxObjects || models.Length > MaxModels)
                throw new InvalidOperationException("Scene requires 1..128 primitives and at most 32 GLB models.");

            for (int i = 0; i < specs.Length; i++)
            {
                EngineJobEnvelope.PrimitiveSpec item = specs[i];
                if (item == null || !Finite(item.x) || !Finite(item.y) || !Finite(item.z) ||
                    !Finite(item.rotation_x) || !Finite(item.rotation_y) || !Finite(item.rotation_z) ||
                    !Finite(item.scale) || Mathf.Abs(item.x) > MaxCoordinate ||
                    Mathf.Abs(item.y) > MaxCoordinate || Mathf.Abs(item.z) > MaxCoordinate ||
                    item.scale <= 0.01f || item.scale > MaxScale ||
                    !Finite(item.mass) || item.mass <= 0.001f || item.mass > 10000f ||
                    (!item.physics_enabled && (item.is_kinematic || !item.use_gravity)))
                    throw new InvalidOperationException("Invalid transform or physics settings in object " + i);

                PrimitiveType type;
                if (!Enum.TryParse(item.type, true, out type) ||
                    (type != PrimitiveType.Cube && type != PrimitiveType.Sphere &&
                     type != PrimitiveType.Capsule && type != PrimitiveType.Cylinder &&
                     type != PrimitiveType.Plane))
                    throw new InvalidOperationException("Unsupported primitive type in object " + i);

                Color parsed;
                if (!ColorUtility.TryParseHtmlString(
                    string.IsNullOrEmpty(item.color_hex) ? "#B8C7E0" : item.color_hex, out parsed))
                    throw new InvalidOperationException("Invalid color in object " + i);
            }

            for (int i = 0; i < models.Length; i++)
            {
                EngineJobEnvelope.ModelSpec item = models[i];
                if (item == null || !Finite(item.x) || !Finite(item.y) || !Finite(item.z) ||
                    !Finite(item.rotation_x) || !Finite(item.rotation_y) || !Finite(item.rotation_z) ||
                    !Finite(item.scale) || Mathf.Abs(item.x) > MaxCoordinate ||
                    Mathf.Abs(item.y) > MaxCoordinate || Mathf.Abs(item.z) > MaxCoordinate ||
                    item.scale <= 0.01f || item.scale > MaxScale)
                    throw new InvalidOperationException("Invalid transform in GLB model " + i);

                if (!IsAllowedModelUri(item.uri))
                    throw new InvalidOperationException("GLB model URI must use HTTPS or a safe packaged StreamingAssets path: " + i);
            }
        }

        private static bool IsAllowedModelUri(string value)
        {
            if (string.IsNullOrWhiteSpace(value) || value.Length > 2048)
                return false;

            const string streamingPrefix = "streamingassets://";
            if (value.StartsWith(streamingPrefix, StringComparison.Ordinal))
            {
                string relative = value.Substring(streamingPrefix.Length);
                if (!relative.StartsWith("JASSIMModels/", StringComparison.Ordinal) ||
                    relative.StartsWith("/", StringComparison.Ordinal) ||
                    relative.IndexOf('\\\\') >= 0 || relative.IndexOf(':') >= 0)
                    return false;

                string[] segments = relative.Split('/');
                foreach (string segment in segments)
                {
                    if (segment.Length == 0 || segment == "." || segment == "..")
                        return false;
                    foreach (char character in segment)
                        if (!(char.IsLetterOrDigit(character) || character == '-' ||
                              character == '_' || character == '.'))
                            return false;
                }
                return relative.EndsWith(".glb", StringComparison.OrdinalIgnoreCase);
            }

            if (!Uri.TryCreate(value, UriKind.Absolute, out Uri uri))
                return false;
            return uri.Scheme == Uri.UriSchemeHttps;
        }

        private static void IncludeBounds(Vector3 position, float scale, ref Vector3 minimum, ref Vector3 maximum)
        {
            Vector3 extent = Vector3.one * (scale * 0.5f);
            minimum = Vector3.Min(minimum, position - extent);
            maximum = Vector3.Max(maximum, position + extent);
        }

        private static void CreateCamera(Vector3 target, float distance)
        {
            GameObject cameraObject = new GameObject("Main Camera");
            Camera camera = cameraObject.AddComponent<Camera>();
            cameraObject.tag = "MainCamera";
            camera.fieldOfView = 55f;
            camera.nearClipPlane = 0.1f;
            camera.farClipPlane = Mathf.Max(1000f, distance * 20f);
            cameraObject.transform.position = target + new Vector3(distance * 0.8f, distance * 0.65f, -distance * 1.8f);
            cameraObject.transform.LookAt(target);
            SceneOrbitController orbit = cameraObject.AddComponent<SceneOrbitController>();
            orbit.SetFocus(target, distance);
        }

        private static void CreateDirectionalLight()
        {
            GameObject lightObject = new GameObject("JASSIM Key Light");
            Light light = lightObject.AddComponent<Light>();
            light.type = LightType.Directional;
            light.intensity = 1.15f;
            light.color = new Color(1f, 0.96f, 0.88f);
            light.shadows = LightShadows.Soft;
            lightObject.transform.rotation = Quaternion.Euler(48f, -32f, 0f);
            RenderSettings.ambientMode = UnityEngine.Rendering.AmbientMode.Trilight;
            RenderSettings.ambientSkyColor = new Color(0.38f, 0.43f, 0.55f);
            RenderSettings.ambientEquatorColor = new Color(0.22f, 0.24f, 0.29f);
            RenderSettings.ambientGroundColor = new Color(0.08f, 0.09f, 0.12f);
        }

        private static void ApplyMaterial(GameObject target, string htmlColor)
        {
            Color color;
            if (!ColorUtility.TryParseHtmlString(
                string.IsNullOrEmpty(htmlColor) ? "#B8C7E0" : htmlColor, out color))
                color = new Color(0.72f, 0.78f, 0.88f);
            Renderer renderer = target.GetComponent<Renderer>();
            if (renderer == null) return;
            Shader shader = Shader.Find("Universal Render Pipeline/Lit") ??
                            Shader.Find("Standard") ?? Shader.Find("Unlit/Color");
            if (shader == null) return;
            Material material = new Material(shader);
            if (material.HasProperty("_BaseColor")) material.SetColor("_BaseColor", color);
            if (material.HasProperty("_Color")) material.SetColor("_Color", color);
            renderer.sharedMaterial = material;
        }

        private static void ValidateProject()
        {
            if (EditorBuildSettings.scenes == null || EditorBuildSettings.scenes.Length == 0)
                throw new InvalidOperationException("No scenes are configured in Build Settings.");
            Debug.Log("JASSIM project validation passed.");
        }

        private static void BuildAndroid(EngineJobEnvelope job)
        {
            string projectFolder = SafeProjectId(job.project_id);
            string sceneName = SafePathSegment(
                job.payload != null ? job.payload.scene_name : null, "JASSIM_Generated");
            string projectScene = "Assets/JASSIMGenerated/" + projectFolder + "/" + sceneName + ".unity";
            if (!File.Exists(projectScene))
                throw new InvalidOperationException("Generated scene for this project was not found: " + projectScene);
            EditorBuildSettings.scenes = new[] { new EditorBuildSettingsScene(projectScene, true) };
            string output = Environment.GetEnvironmentVariable("JASSIM_ENGINE_OUTPUT_APK");
            if (string.IsNullOrEmpty(output))
                throw new InvalidOperationException("Missing APK output path.");
            if (!BuildPipeline.IsBuildTargetSupported(BuildTargetGroup.Android, BuildTarget.Android))
                throw new InvalidOperationException("Android Build Support is not installed in this Unity Editor.");
            if (!EditorUserBuildSettings.SwitchActiveBuildTarget(BuildTargetGroup.Android, BuildTarget.Android))
                throw new InvalidOperationException("Could not switch Unity to the Android build target.");
            string directory = Path.GetDirectoryName(output);
            if (!string.IsNullOrEmpty(directory)) Directory.CreateDirectory(directory);
            var enabledScenes = new List<string>();
            foreach (EditorBuildSettingsScene scene in EditorBuildSettings.scenes)
                if (scene.enabled && File.Exists(scene.path)) enabledScenes.Add(scene.path);
            if (enabledScenes.Count == 0)
                throw new InvalidOperationException("No enabled scenes exist in Build Settings.");
            BuildReport report = BuildPipeline.BuildPlayer(new BuildPlayerOptions
            {
                scenes = enabledScenes.ToArray(), locationPathName = output,
                target = BuildTarget.Android, options = BuildOptions.None
            });
            if (report.summary.result != BuildResult.Succeeded)
                throw new InvalidOperationException("Android build failed: " + report.summary.result);
        }

        private static void SaveScene(string projectId, string requestedName)
        {
            string projectFolder = SafeProjectId(projectId);
            string safeName = SafePathSegment(requestedName, "JASSIM_Generated");
            string folder = "Assets/JASSIMGenerated/" + projectFolder;
            Directory.CreateDirectory(folder);
            string path = folder + "/" + safeName + ".unity";
            if (!EditorSceneManager.SaveScene(SceneManager.GetActiveScene(), path))
                throw new InvalidOperationException("Could not save generated scene.");
            EditorBuildSettings.scenes = new[] { new EditorBuildSettingsScene(path, true) };
        }

        private static bool IsValidProjectId(string value)
        {
            if (string.IsNullOrWhiteSpace(value) || value.Length > 64) return false;
            foreach (char ch in value)
                if (!(char.IsLetterOrDigit(ch) || ch == '-' || ch == '_')) return false;
            return true;
        }

        private static string SafeProjectId(string value)
        {
            if (!IsValidProjectId(value))
                throw new InvalidOperationException("Invalid project_id.");
            return value;
        }

        private static string SafePathSegment(string value, string fallback)
        {
            if (string.IsNullOrWhiteSpace(value)) value = fallback;
            char[] safe = value.Substring(0, Mathf.Min(value.Length, 64)).ToCharArray();
            for (int i = 0; i < safe.Length; i++)
            {
                char ch = safe[i];
                if (!(char.IsLetterOrDigit(ch) || ch == '-' || ch == '_'))
                    safe[i] = '_';
            }
            string result = new string(safe).Trim('_');
            if (string.IsNullOrEmpty(result) || result == "." || result == "..")
                throw new InvalidOperationException("Invalid project or scene path segment.");
            return result;
        }

        private static bool Finite(float value)
        {
            return !float.IsNaN(value) && !float.IsInfinity(value);
        }
    }
}
#endif
