using System;
using System.Text;
using System.Threading;
using UnityEngine;
using UnityEngine.Networking;

namespace JASSIM.UnityEngine
{
    public sealed class EngineApiClient : MonoBehaviour, IEngineJobTransport
    {
        [SerializeField] private string apiBaseUrl = "";
        [SerializeField] private int timeoutSeconds = 30;
        private string sessionToken = "";

        public void Configure(string httpsApiBaseUrl, string bearerSessionToken)
        {
            apiBaseUrl = (httpsApiBaseUrl ?? "").Trim().TrimEnd('/');
            sessionToken = bearerSessionToken ?? "";
        }

        public void Submit(EngineCommand command, Action<EngineJob> onAccepted,
            Action<string> onError, CancellationToken cancellationToken)
        {
            if (!EngineCommandValidator.TryValidate(command, out var validationError))
            {
                onError?.Invoke(validationError);
                return;
            }
            if (command == null || string.IsNullOrWhiteSpace(command.project_id) ||
                string.IsNullOrWhiteSpace(command.operation) || command.payload == null)
            {
                onError?.Invoke("invalid_engine_command");
                return;
            }

            if (!Uri.TryCreate(apiBaseUrl, UriKind.Absolute, out var uri) ||
                uri.Scheme != Uri.UriSchemeHttps)
            {
                onError?.Invoke("A valid HTTPS JASSIM API URL is required.");
                return;
            }

            StartCoroutine(PostJob(command, onAccepted, onError, cancellationToken));
        }

        private System.Collections.IEnumerator PostJob(EngineCommand command,
            Action<EngineJob> onAccepted, Action<string> onError, CancellationToken token)
        {
            var body = JsonUtility.ToJson(command);
            using (var request = new UnityWebRequest(apiBaseUrl + "/api/engine/jobs", "POST"))
            {
                request.uploadHandler = new UploadHandlerRaw(Encoding.UTF8.GetBytes(body));
                request.downloadHandler = new DownloadHandlerBuffer();
                request.timeout = Mathf.Clamp(timeoutSeconds, 5, 120);
                request.SetRequestHeader("Content-Type", "application/json");
                if (!string.IsNullOrEmpty(sessionToken))
                    request.SetRequestHeader("Authorization", "Bearer " + sessionToken);

                yield return request.SendWebRequest();

                if (token.IsCancellationRequested)
                {
                    onError?.Invoke("cancelled");
                    yield break;
                }

                if (request.result != UnityWebRequest.Result.Success)
                {
                    onError?.Invoke("http_" + request.responseCode + ": " + request.error);
                    yield break;
                }

                EngineJobEnvelope envelope;
                try { envelope = JsonUtility.FromJson<EngineJobEnvelope>(request.downloadHandler.text); }
                catch (Exception ex) { onError?.Invoke("invalid_server_response: " + ex.Message); yield break; }

                if (envelope == null || envelope.job == null ||
                    string.IsNullOrEmpty(envelope.job.job_id))
                {
                    onError?.Invoke(envelope != null && !string.IsNullOrEmpty(envelope.error)
                        ? envelope.error : "missing_job_in_response");
                    yield break;
                }

                onAccepted?.Invoke(envelope.job);
            }
        }
    }
}
