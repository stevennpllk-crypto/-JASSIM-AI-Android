using System;
using System.Collections.Generic;
using UnityEngine;

namespace JASSIM.UnityEngine
{
    [Serializable]
    public sealed class SceneObjectSpec
    {
        public string name = "Object";
        public string shape = "Cube";
        public Vector3 position = Vector3.zero;
        public Vector3 rotation = Vector3.zero;
        public Vector3 scale = Vector3.one;
        public Color color = Color.white;
    }

    [Serializable]
    public sealed class SceneSpec
    {
        public string sceneName = "Generated Scene";
        public SceneObjectSpec[] objects = Array.Empty<SceneObjectSpec>();
    }

    public sealed class SceneTemplateBuilder : MonoBehaviour
    {
        public const int MaxObjects = 128;
        public const float MaxCoordinate = 1000f;
        [SerializeField] private Transform generatedRoot;
        private readonly HashSet<Material> ownedMaterials = new HashSet<Material>();

        public bool TryBuild(SceneSpec spec, out string error)
        {
            error = null;
            if (spec == null || spec.objects == null)
            {
                error = "A scene specification with an objects array is required.";
                return false;
            }
            if (spec.objects.Length > MaxObjects)
            {
                error = "Scene exceeds the object limit.";
                return false;
            }

            foreach (var item in spec.objects)
            {
                if (item == null || !AllowedShape(item.shape))
                {
                    error = "Scene contains an unsupported primitive.";
                    return false;
                }
                if (!Bounded(item.position) || !Bounded(item.rotation) ||
                    !Bounded(item.scale) || item.scale.x <= 0 ||
                    item.scale.y <= 0 || item.scale.z <= 0)
                {
                    error = "Scene contains an out-of-range transform.";
                    return false;
                }
            }

            // Build off to the side. The current scene remains intact until every
            // requested object and material has been created successfully.
            GameObject candidateObject = new GameObject("JASSIM Generated Objects (Staging)");
            Transform candidateRoot = candidateObject.transform;
            var candidateMaterials = new HashSet<Material>();
            candidateRoot.SetParent(transform, false);
            try
            {
                candidateRoot.name = string.IsNullOrWhiteSpace(spec.sceneName)
                    ? "JASSIM Generated Objects" : spec.sceneName.Substring(0, Mathf.Min(spec.sceneName.Length, 80));

                foreach (var item in spec.objects)
                {
                    var primitive = (PrimitiveType)Enum.Parse(typeof(PrimitiveType), item.shape);
                    var gameObject = GameObject.CreatePrimitive(primitive);
                    gameObject.name = string.IsNullOrWhiteSpace(item.name)
                        ? item.shape : item.name.Substring(0, Mathf.Min(item.name.Length, 80));
                    gameObject.transform.SetParent(candidateRoot, false);
                    gameObject.transform.localPosition = item.position;
                    gameObject.transform.localEulerAngles = item.rotation;
                    gameObject.transform.localScale = item.scale;

                    var renderer = gameObject.GetComponent<Renderer>();
                    if (renderer != null)
                    {
                        var shader = Shader.Find("Universal Render Pipeline/Lit") ??
                                     Shader.Find("Standard") ?? Shader.Find("Sprites/Default");
                        if (shader != null)
                        {
                            var material = new Material(shader);
                            candidateMaterials.Add(material);
                            material.color = item.color;
                            renderer.material = material;
                        }
                    }
                }
            }
            catch (Exception exception)
            {
                DestroyGeneratedRoot(candidateRoot, candidateMaterials);
                error = "Scene generation failed; the previous scene was preserved. " + exception.Message;
                return false;
            }

            Transform previousRoot = generatedRoot;
            generatedRoot = candidateRoot;
            generatedRoot.name = string.IsNullOrWhiteSpace(spec.sceneName)
                ? "JASSIM Generated Objects" : spec.sceneName.Substring(0, Mathf.Min(spec.sceneName.Length, 80));
            if (previousRoot != null && previousRoot != generatedRoot)
                DestroyGeneratedRoot(previousRoot, ownedMaterials);
            ownedMaterials.Clear();
            foreach (var material in candidateMaterials)
                ownedMaterials.Add(material);

            return true;
        }

        public void ClearGenerated()
        {
            if (generatedRoot == null) return;
            Transform previousRoot = generatedRoot;
            generatedRoot = null;
            DestroyGeneratedRoot(previousRoot, ownedMaterials);
        }

        private void OnDestroy()
        {
            ClearGenerated();
        }

        private static void DestroyGeneratedRoot(Transform root, HashSet<Material> materials)
        {
            if (materials != null)
            {
                foreach (var material in materials)
                {
                    if (material != null)
                        Destroy(material);
                }
                materials.Clear();
            }

            if (root != null)
                Destroy(root.gameObject);
        }

        private static bool AllowedShape(string shape)
        {
            return shape == "Cube" || shape == "Sphere" ||
                   shape == "Capsule" || shape == "Cylinder" || shape == "Plane";
        }

        private static bool Bounded(Vector3 value)
        {
            return Mathf.Abs(value.x) <= MaxCoordinate &&
                   Mathf.Abs(value.y) <= MaxCoordinate &&
                   Mathf.Abs(value.z) <= MaxCoordinate;
        }
    }
}
