using System;
using System.Collections.Generic;

namespace JASSIM.UnityEngine
{
    public static class EngineCommandValidator
    {
        public const int MaxCommandIdLength = 64;
        public const int MaxPayloadLength = 32768;

        private static readonly HashSet<string> AllowedOperations =
            new HashSet<string>(StringComparer.Ordinal)
            {
                "project.create",
                "scene.generate",
                "project.validate",
                "build.android",
                "build.status"
            };

        public static bool TryValidate(EngineCommand command, out string error)
        {
            error = null;
            if (command == null)
            {
                error = "Command is required.";
                return false;
            }

            if (string.IsNullOrWhiteSpace(command.commandId) ||
                command.commandId.Length > MaxCommandIdLength)
            {
                error = "Command ID is missing or too long.";
                return false;
            }

            for (int i = 0; i < command.commandId.Length; i++)
            {
                char c = command.commandId[i];
                if (!(char.IsLetterOrDigit(c) || c == '-' || c == '_'))
                {
                    error = "Command ID contains unsupported characters.";
                    return false;
                }
            }

            if (string.IsNullOrWhiteSpace(command.operation) ||
                !AllowedOperations.Contains(command.operation))
            {
                error = "Unsupported engine operation.";
                return false;
            }

            if (command.payloadJson == null ||
                command.payloadJson.Length > MaxPayloadLength)
            {
                error = "Payload is missing or exceeds the size limit.";
                return false;
            }

            return true;
        }
    }
}
