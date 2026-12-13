using System;
using System.Threading;
using UnityEngine;
using UnityEngine.Events;

namespace JASSIM.UnityEngine
{
    [Serializable] public sealed class EngineJobEvent : UnityEvent<EngineJob> { }
    [Serializable] public sealed class EngineStringEvent : UnityEvent<string> { }

    /// <summary>Submits an engine job and polls its server-side status until terminal.</summary>
    public sealed class EngineJobRunner : MonoBehaviour
    {
        [SerializeField] private EngineApiClient api;
        [SerializeField, Min(1f)] private float pollIntervalSeconds = 3f;
        [SerializeField, Min(30f)] private float maxWaitSeconds = 1800f;
        public EngineJobEvent OnJobUpdated = new EngineJobEvent();
        public EngineStringEvent OnError = new EngineStringEvent();
        private CancellationTokenSource cancellation;
        private bool busy;

        public void Submit(string projectId, string operation, EnginePayload payload)
        {
            if (busy)
            {
                OnError.Invoke("An engine job is already being monitored.");
                return;
            }
            if (api == null)
            {
                OnError.Invoke("Engine API client is not assigned.");
                return;
            }
            cancellation = new CancellationTokenSource();
            busy = true;
            var command = new EngineCommand(projectId, operation, payload);
            api.Submit(command, OnAccepted, Fail, cancellation.Token);
        }

        public void CancelMonitoring()
        {
            busy = false;
            if (cancellation != null)
            {
                cancellation.Cancel();
                cancellation.Dispose();
                cancellation = null;
            }
        }

        private void OnAccepted(EngineJob job)
        {
            if (job == null)
            {
                Fail("empty_job_response");
                return;
            }
            OnJobUpdated.Invoke(job);
            if (job.status == "queued" || job.status == "running")
                StartCoroutine(Poll(job.job_id, cancellation.Token));
            else
                Finish();
        }

        private System.Collections.IEnumerator Poll(string jobId, CancellationToken token)
        {
            float elapsed = 0f;
            while (busy && !token.IsCancellationRequested && elapsed < maxWaitSeconds)
            {
                bool received = false;
                api.GetJob(jobId, job =>
                {
                    received = true;
                    if (job == null) { Fail("empty_job_status"); return; }
                    OnJobUpdated.Invoke(job);
                    if (job.status == "succeeded" || job.status == "failed" ||
                        job.status == "cancelled") Finish();
                }, message =>
                {
                    received = true;
                    Fail(message);
                }, token);

                float requestWait = 0f;
                while (!received && busy && !token.IsCancellationRequested && requestWait < 60f)
                {
                    yield return null;
                    requestWait += Time.deltaTime;
                    elapsed += Time.deltaTime;
                }
                if (!received && busy)
                {
                    Fail("job_status_request_timeout");
                    yield break;
                }
                if (!busy || token.IsCancellationRequested) yield break;

                float delay = Mathf.Max(1f, pollIntervalSeconds);
                yield return new WaitForSeconds(delay);
                elapsed += delay;
            }
            if (!token.IsCancellationRequested && busy)
                Fail("job_monitor_timeout");
        }

        private void Fail(string message)
        {
            if (!busy) return;
            OnError.Invoke(message);
            Finish();
        }

        private void Finish()
        {
            busy = false;
            if (cancellation != null)
            {
                cancellation.Dispose();
                cancellation = null;
            }
        }

        private void OnDestroy()
        {
            if (cancellation != null)
            {
                cancellation.Cancel();
                cancellation.Dispose();
                cancellation = null;
            }
        }
    }
}
