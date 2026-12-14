using System;
using System.Collections.Generic;
using UnityEngine;

namespace JASSIM.UnityEngine
{
    public static class EngineCommandValidator
    {
        public const int MaxPayloadLength = 32768;

        private static readonly HashSet<string> AllowedOperations =
            new HashSet<string>(StringComparer.Ordinal)
            {
                "project.create", "scene.generate",
                "project.validate", "build.android"
            };

        private static bool ValidId(string value)
        {
            if (string.IsNullOrWhiteSpace(value) || value.Length > 64) return false;
            foreach (char c in value)
                if (!(char.IsLetterOrDigit(c) || c == '-' || c == '_')) return false;
            return true;
        }

        public static bool TryValidate(EngineCommand command, out string error)
        {
            error = null;
            if (command == null) { error = "Command is required."; return false; }
            if (!ValidId(command.project_id)) { error = "Invalid project ID."; return false; }
            if (string.IsNullOrWhiteSpace(command.operation) ||
                !AllowedOperations.Contains(command.operation))
            { error = "Unsupported engine operation."; return false; }
            if (command.payload == null) { error = "Payload is required."; return false; }

            string payloadJson = JsonUtility.ToJson(command.payload);
            if (payloadJson.Length > MaxPayloadLength)
            { error = "Payload exceeds the size limit."; return false; }
            return true;
        }
    }
}
