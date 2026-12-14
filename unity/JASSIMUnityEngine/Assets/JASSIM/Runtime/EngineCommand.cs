using System;

namespace JASSIM.UnityEngine
{
    [Serializable]
    public sealed class EnginePayload
    {
        public string prompt = "";
        public string template = "";
        public string scene_name = "";
        public string target = "";
    }

    [Serializable]
    public sealed class EngineCommand
    {
        public string project_id;
        public string operation;
        public EnginePayload payload;

        public EngineCommand(string projectId, string operation, EnginePayload payload)
        {
            this.project_id = projectId;
            this.operation = operation;
            this.payload = payload ?? new EnginePayload();
        }
    }

    [Serializable]
    public sealed class EngineJob
    {
        public string job_id;
        public string project_id;
        public string operation;
        public string status;
        public int progress;
        public string message;
        public string artifact_url;
        public string created_at;
        public string updated_at;
    }

    [Serializable]
    public sealed class EngineJobEnvelope
    {
        public EngineJob job;
        public string error;
    }
}
