using System.Collections.Generic;
using UnityEngine;
namespace JASSIM.UnityEngine {
 [CreateAssetMenu(menuName="JASSIM/Project Catalog",fileName="ProjectCatalog")]
 public sealed class ProjectCatalog:ScriptableObject {
  [SerializeField] private List<EngineProject> projects=new List<EngineProject>();
  public IReadOnlyList<EngineProject> Projects=>projects;
  public bool TryAdd(EngineProject p){
   if(p==null||!EngineValidation.IsValidId(p.projectId)||projects.Exists(x=>x.projectId==p.projectId))return false;
   projects.Add(p);return true;
  }
  public bool TryGet(string id,out EngineProject p){p=projects.Find(x=>x.projectId==id);return p!=null;}
 }
}
