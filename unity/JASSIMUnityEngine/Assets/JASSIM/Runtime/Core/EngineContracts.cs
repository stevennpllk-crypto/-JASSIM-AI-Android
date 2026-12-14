using System;

namespace JASSIM.UnityEngine
{
    // Shared project-validation helpers retained for the project catalog.
    // EngineCommand and EngineJob are defined by the active job API contracts
    // in EngineCommand.cs; defining them here as well breaks Unity compilation.
    [Serializable]
    public sealed class EngineApiEnvelope<T>
    {
        public bool success;
        public string error;
        public T data;
    }

    [Serializable]
    public sealed class EngineProject
    {
        public string projectId;
        public string name;
        public string template;
        public string createdAt;
        public string updatedAt;
    }

    public static class EngineValidation
    {
        public const int MaxPayloadChars = 32768;

        public static readonly string[] AllowedOperations =
        {
            "project.create", "project.list", "scene.generate", "scene.validate",
            "project.validate", "build.android", "build.status", "job.cancel"
        };

        public static bool IsValidId(string value)
        {
            if (string.IsNullOrWhiteSpace(value) || value.Length > 64)
                return false;

            foreach (char c in value)
                if (!(char.IsLetterOrDigit(c) || c == '-' || c == '_'))
                    return false;

            return true;
        }

        public static bool IsAllowedOperation(string operation)
        {
            if (string.IsNullOrWhiteSpace(operation))
                return false;

            foreach (string item in AllowedOperations)
                if (item == operation)
                    return true;

            return false;
        }
    }
}
