using System;
using System.Threading.Tasks;
using GLTFast;
using UnityEngine;

namespace Jassim.Runtime.Assets
{
    /// <summary>
    /// Loads a glTF 2.0 binary model through the project's pinned glTFast package.
    /// Sources must be HTTPS URLs or explicit file:// URIs; arbitrary schemes are rejected.
    /// </summary>
    public sealed class GlbRuntimeLoader : MonoBehaviour
    {
        [SerializeField] private string sourceUri;
        [SerializeField] private Transform parentOverride;
        [SerializeField] private bool loadOnStart;

        private GltfImport activeImport;
        private bool loading;

        private async void Start()
        {
            if (loadOnStart && !string.IsNullOrWhiteSpace(sourceUri))
                await LoadSource(sourceUri);
        }

        public async Task<bool> LoadSource(string uri)
        {
            if (loading)
            {
                Debug.LogWarning("JASSIM_GLB_LOAD_SKIPPED: another model is loading.", this);
                return false;
            }

            if (!IsAllowedUri(uri, out string normalized))
            {
                Debug.LogError("JASSIM_GLB_INVALID_URI: only HTTPS and file URIs are accepted.", this);
                return false;
            }

            loading = true;
            GltfImport candidate = new GltfImport();
            try
            {
                bool loaded = await candidate.Load(normalized);
                if (!loaded)
                {
                    Debug.LogError("JASSIM_GLB_PARSE_FAILED: glTFast could not load the model.", this);
                    return false;
                }

                Transform target = parentOverride != null ? parentOverride : transform;
                bool instantiated = await candidate.InstantiateMainSceneAsync(target);
                if (!instantiated)
                {
                    Debug.LogError("JASSIM_GLB_INSTANTIATE_FAILED: model scene could not be instantiated.", this);
                    return false;
                }

                GltfImport previousImport = activeImport;
                activeImport = candidate;
                candidate = null;
                previousImport?.Dispose();
                Debug.Log("JASSIM_GLB_LOADED: " + normalized, this);
                return true;
            }
            catch (Exception exception)
            {
                Debug.LogError("JASSIM_GLB_LOAD_FAILED: " + exception.Message, this);
                return false;
            }
            finally
            {
                candidate?.Dispose();
                loading = false;
            }
        }

        private static bool IsAllowedUri(string value, out string normalized)
        {
            normalized = null;
            if (string.IsNullOrWhiteSpace(value) || value.Length > 2048)
                return false;

            if (!Uri.TryCreate(value, UriKind.Absolute, out Uri uri))
                return false;

            if (uri.Scheme == Uri.UriSchemeHttps)
            {
                normalized = uri.AbsoluteUri;
                return true;
            }

            if (uri.IsFile)
            {
                normalized = uri.AbsoluteUri;
                return true;
            }

            return false;
        }

        private void OnDestroy()
        {
            activeImport?.Dispose();
            activeImport = null;
        }
    }
}
