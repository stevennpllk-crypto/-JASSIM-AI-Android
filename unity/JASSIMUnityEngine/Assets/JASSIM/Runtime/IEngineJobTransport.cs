using System;
using System.Threading;

namespace JASSIM.UnityEngine
{
    // Transport is deliberately an interface until the backend job API is implemented
    // and its authentication, ownership, and persistence contract is tested.
    public interface IEngineJobTransport
    {
        void Submit(
            EngineCommand command,
            Action<EngineJob> onAccepted,
            Action<string> onError,
            CancellationToken cancellationToken);
    }
}
