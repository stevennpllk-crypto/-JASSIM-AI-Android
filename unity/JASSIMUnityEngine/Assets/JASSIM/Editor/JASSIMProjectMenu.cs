#if UNITY_EDITOR
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
namespace JASSIM.UnityEngine.Editor {
 public static class JASSIMProjectMenu {
  [MenuItem("JASSIM/Create Starter Scene")]
  public static void CreateStarterScene(){
   var scene=EditorSceneManager.NewScene(NewSceneSetup.DefaultGameObjects,NewSceneMode.Single);
   var root=new GameObject("JASSIM Engine Bootstrap");root.AddComponent<SceneBootstrap>();
   System.IO.Directory.CreateDirectory("Assets/JASSIM/Scenes");
   EditorSceneManager.SaveScene(scene,"Assets/JASSIM/Scenes/JASSIM_Starter.unity");
   AssetDatabase.Refresh();Debug.Log("JASSIM starter scene created.");
  }
 }
}
#endif
