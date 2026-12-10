// DEPRECATED: early draft duplicate of the same idea as alg1unity.cs, with the same gap this one
// had (only OnPostprocessAllAssets implemented, so it can confirm invocation of one of the 25
// Table 6 import IMPs, not all of them). Kept for reference; alg1unity.cs is the fixed,
// comprehensive implementation — don't copy both into the same project, their logs would
// otherwise look confusingly redundant.
using UnityEngine;
using UnityEditor;
using System.Diagnostics;
using System.Reflection;


public class Algorithm1_Extractor : AssetPostprocessor
{
    
    static void OnPostprocessAllAssets(string[] importedAssets, string[] deletedAssets, string[] movedAssets, string[] movedFromAssetPaths)
    {
     
        if (importedAssets.Length == 0) return;

      
        StackTrace trace = new StackTrace();

        foreach (StackFrame frame in trace.GetFrames())
        {
            MethodBase method = frame.GetMethod(); 
            
            if (method != null)
            {
       
                System.Type declaringType = method.DeclaringType;
                string className = declaringType != null ? declaringType.Name : "Global";
                
        
                string signature = className + "." + method.Name;

                UnityEngine.Debug.Log("[Alg1-Extractor] Captured Signature: " + signature);
            }
        }
    }
}
