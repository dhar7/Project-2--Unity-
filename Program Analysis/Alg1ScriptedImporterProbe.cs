// Group 6 in Table 6 — ScriptedImporter.OnImportAsset() — is a different mechanism from the
// AssetPostprocessor callbacks in alg1unity.cs: it's Unity's custom-importer registration, which
// only fires for a file whose extension is registered to this importer. It needs its own asset
// (any file named "*.alg1probe") to exist in the project before an import pass reaches it;
// alg1unity_seed_assets.cs creates one.
#if UNITY_EDITOR
using System.Diagnostics;
using System.Reflection;
using UnityEditor.AssetImporters;
using UnityEngine;

[ScriptedImporter(1, "alg1probe")]
public sealed class Alg1ScriptedImporterProbe : ScriptedImporter
{
    public override void OnImportAsset(AssetImportContext ctx)
    {
        UnityEngine.Debug.Log("[Alg1Unity][Import] CONFIRMED ScriptedImporter.OnImportAsset");

        var trace = new StackTrace();
        var frames = trace.GetFrames();
        if (frames != null)
        {
            foreach (var frame in frames)
            {
                MethodBase method = frame?.GetMethod();
                if (method == null)
                {
                    continue;
                }
                var declaringType = method.DeclaringType;
                var className = declaringType != null ? declaringType.Name : "Global";
                UnityEngine.Debug.Log($"[Alg1Unity][Import][ScriptedImporter.OnImportAsset] {className}.{method.Name}");
            }
        }

        // Satisfy the pipeline with a placeholder object so the import doesn't just fail.
        var placeholder = ScriptableObject.CreateInstance<Alg1ProbeAsset>();
        ctx.AddObjectToAsset("main", placeholder);
        ctx.SetMainObject(placeholder);
    }
}

public sealed class Alg1ProbeAsset : ScriptableObject
{
}
#endif
