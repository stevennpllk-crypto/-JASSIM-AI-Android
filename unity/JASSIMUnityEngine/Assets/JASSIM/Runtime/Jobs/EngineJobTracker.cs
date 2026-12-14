using System;
using System.Collections.Generic;
using UnityEngine;

namespace JASSIM.UnityEngine
{
    public sealed class EngineJobTracker : MonoBehaviour
    {
        private readonly Dictionary<string, EngineJob> jobs =
            new Dictionary<string, EngineJob>();

        public event Action<EngineJob> JobChanged;

        public void Track(EngineJob job)
        {
            if (job == null || !IsValidJobId(job.job_id))
                return;

            jobs[job.job_id] = job;
            JobChanged?.Invoke(job);
        }

        public bool TryGet(string id, out EngineJob job)
        {
            return jobs.TryGetValue(id, out job);
        }

        public IReadOnlyCollection<EngineJob> Jobs => jobs.Values;

        private static bool IsValidJobId(string value)
        {
            if (string.IsNullOrWhiteSpace(value) || value.Length != 24)
                return false;

            foreach (char c in value)
                if (!(char.IsLetterOrDigit(c) || c == '-' || c == '_'))
                    return false;

            return true;
        }
    }
}
