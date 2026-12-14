using System;
using System.Threading;
namespace JASSIM.UnityEngine {
 public interface IEngineTransport {
  void Submit(EngineCommand command,Action<EngineJob> accepted,Action<string> failed,CancellationToken cancellationToken);
  void GetJob(string jobId,Action<EngineJob> completed,Action<string> failed,CancellationToken cancellationToken);
 }
}
