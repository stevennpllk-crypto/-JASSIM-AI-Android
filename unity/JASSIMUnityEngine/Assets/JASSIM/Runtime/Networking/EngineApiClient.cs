using System;
using System.Text;
using System.Threading;
using UnityEngine;
using UnityEngine.Networking;
namespace JASSIM.UnityEngine {
 public sealed class EngineApiClient:MonoBehaviour,IEngineTransport {
  [SerializeField] private string apiBaseUrl="";
  [SerializeField] private int requestTimeoutSeconds=30;
  private string sessionToken;
  public void SetSessionToken(string token){sessionToken=token??"";}
  private bool ValidateBaseUrl(out string error){
   error=null;
   if(!Uri.TryCreate(apiBaseUrl,UriKind.Absolute,out var uri)||uri.Scheme!=Uri.UriSchemeHttps){error="A valid HTTPS engine API URL must be configured.";return false;}
   return true;
  }
  public void Submit(EngineCommand command,Action<EngineJob> accepted,Action<string> failed,CancellationToken ct){
   if(!EngineValidation.Validate(command,out var e)){failed?.Invoke(e);return;}
   if(!ValidateBaseUrl(out e)){failed?.Invoke(e);return;}
   StartCoroutine(PostJson("/api/engine/jobs",JsonUtility.ToJson(command),j=>accepted?.Invoke(JsonUtility.FromJson<EngineJob>(j)),failed,ct));
  }
  public void GetJob(string jobId,Action<EngineJob> completed,Action<string> failed,CancellationToken ct){
   if(!EngineValidation.IsValidId(jobId)){failed?.Invoke("invalid_job_id");return;}
   if(!ValidateBaseUrl(out var e)){failed?.Invoke(e);return;}
   StartCoroutine(GetJson("/api/engine/jobs/"+UnityWebRequest.EscapeURL(jobId),j=>completed?.Invoke(JsonUtility.FromJson<EngineJob>(j)),failed,ct));
  }
  private System.Collections.IEnumerator PostJson(string path,string body,Action<string> done,Action<string> failed,CancellationToken ct){
   using(var r=new UnityWebRequest(apiBaseUrl.TrimEnd('/')+path,"POST")){
    r.uploadHandler=new UploadHandlerRaw(Encoding.UTF8.GetBytes(body));r.downloadHandler=new DownloadHandlerBuffer();
    r.timeout=Mathf.Clamp(requestTimeoutSeconds,5,120);r.SetRequestHeader("Content-Type","application/json");
    if(!string.IsNullOrEmpty(sessionToken))r.SetRequestHeader("Authorization","Bearer "+sessionToken);
    yield return r.SendWebRequest();
    if(ct.IsCancellationRequested){failed?.Invoke("cancelled");yield break;}
    if(r.result!=UnityWebRequest.Result.Success)failed?.Invoke("http_"+r.responseCode+": "+r.error);else done?.Invoke(r.downloadHandler.text);
   }
  }
  private System.Collections.IEnumerator GetJson(string path,Action<string> done,Action<string> failed,CancellationToken ct){
   using(var r=UnityWebRequest.Get(apiBaseUrl.TrimEnd('/')+path)){
    r.downloadHandler=new DownloadHandlerBuffer();r.timeout=Mathf.Clamp(requestTimeoutSeconds,5,120);
    if(!string.IsNullOrEmpty(sessionToken))r.SetRequestHeader("Authorization","Bearer "+sessionToken);
    yield return r.SendWebRequest();
    if(ct.IsCancellationRequested){failed?.Invoke("cancelled");yield break;}
    if(r.result!=UnityWebRequest.Result.Success)failed?.Invoke("http_"+r.responseCode+": "+r.error);else done?.Invoke(r.downloadHandler.text);
   }
  }
 }
}
