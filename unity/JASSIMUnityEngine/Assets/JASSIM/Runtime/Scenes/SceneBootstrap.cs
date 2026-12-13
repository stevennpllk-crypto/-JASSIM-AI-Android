using UnityEngine;
namespace JASSIM.UnityEngine {
 public sealed class SceneBootstrap:MonoBehaviour {
  [SerializeField] private Camera targetCamera; [SerializeField] private Light keyLight;
  private void Awake(){
   if(targetCamera==null)targetCamera=Camera.main;
   if(targetCamera!=null){targetCamera.clearFlags=CameraClearFlags.SolidColor;targetCamera.backgroundColor=new Color(.025f,.035f,.075f);targetCamera.transform.position=new Vector3(0,2,-8);targetCamera.transform.rotation=Quaternion.Euler(8,0,0);}
   if(keyLight==null){var go=new GameObject("JASSIM Key Light");keyLight=go.AddComponent<Light>();keyLight.type=LightType.Directional;go.transform.rotation=Quaternion.Euler(45,-30,0);}
  }
 }
}
