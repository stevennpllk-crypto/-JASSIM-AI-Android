using System;

namespace JASSIM.UnityEngine
{
    [Serializable]
    public sealed class EngineCommand
    {
        public string commandId;
        public string operation;
        public string payloadJson;

        public EngineCommand(string commandId, string operation, string payloadJson)
        {
            this.commandId = commandId;
            this.operation = operation;
            this.payloadJson = payloadJson;
        }
    }

    public enum EngineJobStatus
    {
        Queued,
        Running,
        Succeeded,
        Failed,
        Cancelled
    }

    [Serializable]
    public sealed class EngineJob
    {
        public string jobId;
        public string commandId;
        public string operation;
        public EngineJobStatus status;
        public string message;
        public long createdUnixSeconds;
        public long updatedUnixSeconds;
    }
}
