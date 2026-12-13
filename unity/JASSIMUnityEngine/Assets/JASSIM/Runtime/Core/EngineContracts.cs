using System;
using UnityEngine;
namespace JASSIM.UnityEngine {
 public enum EngineJobState { Queued, Running, Succeeded, Failed, Cancelled }
 [Serializable] public sealed class EngineJob {
  public string jobId, projectId, operation; public EngineJobState state; public float progress;
  public string message, artifactUrl; public long createdAtUnix, updatedAtUnix;
 }
 [Serializable] public sealed class EngineCommand {
  public string commandId, projectId, operation, payloadJson;
 }
 [Serializable] public sealed class EngineApiEnvelope<T> { public bool success; public string error; public T data; }
 [Serializable] public sealed class EngineProject {
  public string projectId, name, template, createdAt, updatedAt;
 }
 public static class EngineValidation {
  public const int MaxPayloadChars=32768;
  public static readonly string[] AllowedOperations={"project.create","project.list","scene.generate","scene.validate","project.validate","build.android","build.status","job.cancel"};
  public static bool IsValidId(string value) {
   if(string.IsNullOrWhiteSpace(value)||value.Length>64)return false;
   foreach(char c in value) if(!(char.IsLetterOrDigit(c)||c=='-'||c=='_'))return false;
   return true;
  }
  public static bool IsAllowedOperation(string op) {
   if(string.IsNullOrWhiteSpace(op))return false;
   foreach(var item in AllowedOperations)if(item==op)return true;
   return false;
  }
  public static bool Validate(EngineCommand c,out string error) {
   error=null;if(c==null){error="command_required";return false;}
   if(!IsValidId(c.commandId)){error="invalid_command_id";return false;}
   if(!IsValidId(c.projectId)){error="invalid_project_id";return false;}
   if(!IsAllowedOperation(c.operation)){error="operation_not_allowed";return false;}
   if(c.payloadJson==null||c.payloadJson.Length>MaxPayloadChars){error="payload_too_large_or_missing";return false;}
   return true;
  }
 }
}
