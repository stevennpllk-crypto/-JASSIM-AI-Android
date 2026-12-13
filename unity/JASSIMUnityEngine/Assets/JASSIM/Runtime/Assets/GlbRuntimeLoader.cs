using System;
using System.Threading.Tasks;
using GLTFast;
using UnityEngine;
using UnityEngine.Networking;

namespace Jassim.Runtime.Assets
{
    /// <summary>
    /// Loads GLB files from HTTPS or packaged StreamingAssets only.
    /// StreamingAssets are fetched with UnityWebRequest so Android jar:file paths work.
    /// </summary>
    public sealed class GlbRuntimeLoader : MonoBehaviour
    {
        private const string StreamingPrefix = "streamingassets://";

        [SerializeField] private string sourceUri;
        [SerializeField] private Transform parentOverride;
        [SerializeField] private bool loadOnStart;

        private GltfImport activeImport;
        private Transform activeInstanceRoot;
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
                Debug.LogError("JASSIM_GLB_INVALID_URI: source URI is not allowed.", this);
                return false;
            }

            loading = true;
            GltfImport candidate = new GltfImport();
            Transform candidateRoot = null;
            try
            {
                bool loaded;
                if (normalized.StartsWith(StreamingPrefix, StringComparison.Ordinal))
                    loaded = await LoadPackagedGlb(candidate, normalized.Substring(StreamingPrefix.Length));
                else
                    loaded = await candidate.Load(normalized);

                if (!loaded)
                {
                    Debug.LogError("JASSIM_GLB_PARSE_FAILED: glTFast could not load the model.", this);
                    return false;
                }

                Transform target = parentOverride != null ? parentOverride : transform;
                var rootObject = new GameObject("JASSIM GLB Instance");
                candidateRoot = rootObject.transform;
                candidateRoot.SetParent(target, false);

                bool instantiated = await candidate.InstantiateMainSceneAsync(candidateRoot);
                if (!instantiated)
                {
                    Debug.LogError("JASSIM_GLB_INSTANTIATE_FAILED: model scene could not be instantiated.", this);
                    return false;
                }

                // Swap only after the new model has loaded and instantiated successfully.
                // A failed replacement therefore leaves the currently visible model intact.
                GltfImport previousImport = activeImport;
                Transform previousRoot = activeInstanceRoot;
                activeImport = candidate;
                activeInstanceRoot = candidateRoot;
                candidate = null;
                candidateRoot = null;

                if (previousRoot != null)
                {
                    previousRoot.gameObject.SetActive(false);
                    Destroy(previousRoot.gameObject);
                }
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
                if (candidateRoot != null)
                    Destroy(candidateRoot.gameObject);
                candidate?.Dispose();
                loading = false;
            }
        }

        private static async Task<bool> LoadPackagedGlb(GltfImport target, string relativePath)
        {
            if (!IsSafeStreamingPath(relativePath))
                throw new InvalidOperationException("Invalid packaged GLB path.");

            string path = Application.streamingAssetsPath + "/" + relativePath;
            using (UnityWebRequest request = UnityWebRequest.Get(path))
            {
                UnityWebRequestAsyncOperation operation = request.SendWebRequest();
                while (!operation.isDone)
                    await Task.Yield();

                if (request.result != UnityWebRequest.Result.Success)
                    throw new InvalidOperationException("StreamingAssets read failed: " + request.error);

                byte[] data = request.downloadHandler != null ? request.downloadHandler.data : null;
                if (data == null || data.Length < 20)
                    throw new InvalidOperationException("Packaged GLB is empty or truncated.");

                return await target.LoadGltfBinary(data);
            }
        }

        private static bool IsSafeStreamingPath(string path)
        {
            if (string.IsNullOrWhiteSpace(path) || path.Length > 240 ||
                path.StartsWith("/", StringComparison.Ordinal) ||
                path.IndexOf('\\') >= 0 || path.IndexOf(':') >= 0)
                return false;

            string[] segments = path.Split('/');
            foreach (string segment in segments)
            {
                if (segment.Length == 0 || segment == "." || segment == "..")
                    return false;
                foreach (char character in segment)
                    if (!(char.IsLetterOrDigit(character) || character == '-' ||
                          character == '_' || character == '.'))
                        return false;
            }
            return true;
        }

        private static bool IsAllowedUri(string value, out string normalized)
        {
            normalized = null;
            if (string.IsNullOrWhiteSpace(value) || value.Length > 2048)
                return false;

            if (value.StartsWith(StreamingPrefix, StringComparison.Ordinal))
            {
                string relative = value.Substring(StreamingPrefix.Length);
                if (!IsSafeStreamingPath(relative))
                    return false;
                normalized = StreamingPrefix + relative;
                return true;
            }

            if (!Uri.TryCreate(value, UriKind.Absolute, out Uri uri))
                return false;

            if (uri.Scheme == Uri.UriSchemeHttps && !string.IsNullOrWhiteSpace(uri.Host) &&
                string.IsNullOrEmpty(uri.UserInfo))
            {
                normalized = uri.AbsoluteUri;
                return true;
            }
            return false;
        }

        private void OnDestroy()
        {
            if (activeInstanceRoot != null)
                Destroy(activeInstanceRoot.gameObject);
            activeInstanceRoot = null;
            activeImport?.Dispose();
            activeImport = null;
        }
    }
}
