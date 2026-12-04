#if UNITY_EDITOR
using System.Collections.Generic;
using System.Diagnostics;
using System.Reflection;
using UnityEditor;
using UnityEditor.Build;
using UnityEditor.Build.Reporting;
using UnityEngine;
using UnityEngine.SceneManagement;

public sealed class Alg1Unity : AssetPostprocessor, IPreprocessBuildWithReport, IProcessSceneWithReport, IPostprocessBuildWithReport
{
    private enum ExecutionContext
    {
        Import,
        Build
    }

    public int callbackOrder => 0;

    private static List<string> Extract(ExecutionContext context, string[] importedAssets)
    {
        var callbacks = new List<string>();
        if (context == ExecutionContext.Import && (importedAssets == null || importedAssets.Length == 0))
        {
            return callbacks;
        }

        var trace = new StackTrace();
        var frames = trace.GetFrames();
        if (frames == null)
        {
            return callbacks;
        }

        foreach (var frame in frames)
        {
            MethodBase method = frame?.GetMethod();
            if (method == null)
            {
                continue;
            }

            var declaringType = method.DeclaringType;
            var className = declaringType != null ? declaringType.Name : "Global";
            var signature = className + "." + method.Name;
            callbacks.Add(signature);
            UnityEngine.Debug.Log($"[Alg1Unity][{context}] {signature}");
        }

        return callbacks;
    }

    private static void OnPostprocessAllAssets(string[] importedAssets, string[] deletedAssets, string[] movedAssets, string[] movedFromAssetPaths)
    {
        Extract(ExecutionContext.Import, importedAssets);
    }

    public void OnPreprocessBuild(BuildReport report)
    {
        Extract(ExecutionContext.Build, null);
    }

    public void OnProcessScene(Scene scene, BuildReport report)
    {
        Extract(ExecutionContext.Build, null);
    }

    public void OnPostprocessBuild(BuildReport report)
    {
        Extract(ExecutionContext.Build, null);
    }
}
#endif
