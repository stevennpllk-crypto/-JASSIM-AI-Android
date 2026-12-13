using System;
using System.Collections.Generic;
using UnityEngine;
namespace JASSIM.UnityEngine {
 public sealed class EngineJobTracker:MonoBehaviour {
  private readonly Dictionary<string,EngineJob> jobs=new Dictionary<string,EngineJob>();
  public event Action<EngineJob> JobChanged;
  public void Track(EngineJob job){if(job==null||!EngineValidation.IsValidId(job.jobId))return;jobs[job.jobId]=job;JobChanged?.Invoke(job);}
  public bool TryGet(string id,out EngineJob job)=>jobs.TryGetValue(id,out job);
  public IReadOnlyCollection<EngineJob> Jobs=>jobs.Values;
 }
}
