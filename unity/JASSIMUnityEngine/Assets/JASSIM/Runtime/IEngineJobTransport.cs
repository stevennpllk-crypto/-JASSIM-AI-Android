using System;
using System.Threading;

namespace JASSIM.UnityEngine
{
    public interface IEngineJobTransport
    {
        void Submit(EngineCommand command, Action<EngineJob> onAccepted,
            Action<string> onError, CancellationToken cancellationToken);
        void GetJob(string jobId, Action<EngineJob> onCompleted,
            Action<string> onError, CancellationToken cancellationToken);
    }
}
