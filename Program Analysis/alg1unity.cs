// Algorithm 1 (trace-based dynamic callback recovery) for Unity.
//
// The previous version of this file only overrode OnPostprocessAllAssets (1 of the 25 import
// IMPs in Table 6) plus 3 of the 4 export IMPs. A single-entry-point stack trace cannot recover
// the other 24 import callbacks, because Unity's AssetPostprocessor dispatch is itself name/
// signature-based reflection over the subclass: Unity only calls OnPreprocessTexture,
// OnPostprocessModel, OnPostprocessAudio, etc. on this class if THIS class implements each of
// them with the exact expected signature, for an asset of the matching type. They are sibling
// callbacks, not ancestors of OnPostprocessAllAssets on the call stack, so capturing a trace from
// inside OnPostprocessAllAssets alone can never show that Unity also invokes the other 24.
//
// Fix: implement every candidate callback from Table 6 so each one can independently confirm (by
// executing at all) that Unity auto-invoked it, and log a full stack trace from each site for IBM
// pipeline-state construction, same as before.
//
// IMPORTANT — signature verification: a handful of these method names/signatures are less common
// and I could not compile/run Unity here to confirm them against 6000.0.32f1's scripting
// reference. Unity's AssetPostprocessor dispatch is reflection-based on exact method name AND
// parameter signature with NO compiler error if it doesn't match an engine-invoked pattern — a
// wrong signature compiles cleanly but is just silently never called, producing a false negative
// in the recovered set with no diagnostic. Before trusting results, check these against the
// Unity Scripting API / IntelliSense for 6000.0.32f1:
//   OnPreprocessSprites, OnPostprocessSprites, OnAssignMaterialModel, OnPostprocessMeshHierarchy,
//   OnPostprocessPrefab, OnPostprocessSpeedTree, OnPostprocessTexture2DArray,
//   OnPostprocessTexture3D, OnPreprocessCameraDescription, OnPreprocessLightDescription,
//   OnPreprocessMaterialDescription, OnPreprocessSpeedTree
// (OnPostprocessAllAssets, OnPreprocessAsset, OnPreprocessTexture, OnPostprocessTexture,
// OnPreprocessModel, OnPostprocessModel, OnPostprocessMaterial, OnPreprocessAnimation,
// OnPostprocessAnimation, OnPreprocessAudio, OnPostprocessAudio, OnPostprocessCubemap, and the 4
// export callbacks are the well-documented, high-confidence ones.)
//
// Also: Unity only invokes a given callback for a MATCHING asset type during import. Importing a
// single icon.png (as the old README step 4 does) can only ever exercise the texture/sprite-
// related callbacks. To exercise the model/animation/audio/cubemap/texture-array/texture-3D/
// camera/light/material-description/speedtree callbacks, the test project's Assets folder needs
// one asset of each corresponding type present before the import pass — see
// alg1unity_seed_assets.cs for the ones that can be generated procedurally in-Editor, and
// README.md for the handful (model with embedded camera+light+animation, an audio clip,
// SpeedTree) that need a real external source file and can't be synthesized from inside the
// Editor.
#if UNITY_EDITOR
using System.Collections.Generic;
using System.Diagnostics;
using System.Reflection;
using UnityEditor;
using UnityEditor.AssetImporters;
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

    // Algorithm 1 core: capture every frame of the current call stack, tagged with the signature
    // of the callback entry point that triggered this capture (confirmed-invoked, since we only
    // ever reach this line from inside an override Unity itself called).
    private static void Extract(string originSignature, ExecutionContext context)
    {
        UnityEngine.Debug.Log($"[Alg1Unity][{context}] CONFIRMED {originSignature}");

        var trace = new StackTrace();
        var frames = trace.GetFrames();
        if (frames == null)
        {
            return;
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
            UnityEngine.Debug.Log($"[Alg1Unity][{context}][{originSignature}] {signature}");
        }
    }

    // ---------------------------------------------------------------- Import: high confidence

    private static void OnPostprocessAllAssets(string[] importedAssets, string[] deletedAssets, string[] movedAssets, string[] movedFromAssetPaths)
    {
        if (importedAssets == null || importedAssets.Length == 0)
        {
            return;
        }
        Extract("AssetPostprocessor.OnPostprocessAllAssets", ExecutionContext.Import);
    }

    private void OnPreprocessAsset()
    {
        Extract("AssetPostprocessor.OnPreprocessAsset", ExecutionContext.Import);
    }

    private void OnPreprocessTexture()
    {
        if (assetPath.Contains("probe_sprite"))
        {
            var spriteImporter = (TextureImporter)assetImporter;
            spriteImporter.textureType = TextureImporterType.Sprite;
            spriteImporter.spriteImportMode = SpriteImportMode.Single;
        }
        else if (assetPath.Contains("probe_cubemap"))
        {
            var cubemapImporter = (TextureImporter)assetImporter;
            cubemapImporter.textureShape = TextureImporterShape.TextureCube;
            cubemapImporter.generateCubemap = TextureImporterGenerateCubemap.Spheremap;
        }
        else if (assetPath.Contains("probe_texture_array"))
        {
            var arraySettings = new TextureImporterSettings();
            var arrayImporter = (TextureImporter)assetImporter;
            arrayImporter.ReadTextureSettings(arraySettings);
            arraySettings.textureShape = TextureImporterShape.Texture2DArray;
            arraySettings.flipbookColumns = 2;
            arraySettings.flipbookRows = 1;
            arrayImporter.SetTextureSettings(arraySettings);
        }
        else if (assetPath.Contains("probe_texture_volume"))
        {
            var volumeSettings = new TextureImporterSettings();
            var volumeImporter = (TextureImporter)assetImporter;
            volumeImporter.ReadTextureSettings(volumeSettings);
            volumeSettings.textureShape = TextureImporterShape.Texture3D;
            volumeSettings.flipbookColumns = 2;
            volumeSettings.flipbookRows = 1;
            volumeImporter.SetTextureSettings(volumeSettings);
        }
        Extract("AssetPostprocessor.OnPreprocessTexture", ExecutionContext.Import);
    }

    private void OnPostprocessTexture(Texture2D texture)
    {
        Extract("AssetPostprocessor.OnPostprocessTexture", ExecutionContext.Import);
    }

    private void OnPreprocessModel()
    {
        if (assetPath.Contains("probe_model_legacy"))
        {
            var legacyImporter = (ModelImporter)assetImporter;
            legacyImporter.materialImportMode = ModelImporterMaterialImportMode.ImportStandard;
        }
        Extract("AssetPostprocessor.OnPreprocessModel", ExecutionContext.Import);
    }

    private void OnPostprocessModel(GameObject g)
    {
        Extract("AssetPostprocessor.OnPostprocessModel", ExecutionContext.Import);
    }

    private void OnPostprocessMaterial(Material material)
    {
        Extract("AssetPostprocessor.OnPostprocessMaterial", ExecutionContext.Import);
    }

    private void OnPreprocessAnimation()
    {
        Extract("AssetPostprocessor.OnPreprocessAnimation", ExecutionContext.Import);
    }

    private void OnPostprocessAnimation(GameObject root, AnimationClip clip)
    {
        Extract("AssetPostprocessor.OnPostprocessAnimation", ExecutionContext.Import);
    }

    private void OnPreprocessAudio()
    {
        Extract("AssetPostprocessor.OnPreprocessAudio", ExecutionContext.Import);
    }

    private void OnPostprocessAudio(AudioClip clip)
    {
        Extract("AssetPostprocessor.OnPostprocessAudio", ExecutionContext.Import);
    }

    private void OnPostprocessCubemap(Cubemap texture)
    {
        Extract("AssetPostprocessor.OnPostprocessCubemap", ExecutionContext.Import);
    }

    // ---------------------------------------------------------------- Import: verify signature

    private void OnPreprocessSprites()
    {
        Extract("AssetPostprocessor.OnPreprocessSprites", ExecutionContext.Import);
    }

    private void OnPostprocessSprites(Texture2D texture, Sprite[] sprites)
    {
        Extract("AssetPostprocessor.OnPostprocessSprites", ExecutionContext.Import);
    }

    private Material OnAssignMaterialModel(Material material, Renderer renderer)
    {
        Extract("AssetPostprocessor.OnAssignMaterialModel", ExecutionContext.Import);
        return null; // null/default = let Unity's normal assignment stand.
    }

    private void OnPostprocessMeshHierarchy(GameObject root)
    {
        Extract("AssetPostprocessor.OnPostprocessMeshHierarchy", ExecutionContext.Import);
    }

    private void OnPostprocessPrefab(GameObject prefab)
    {
        Extract("AssetPostprocessor.OnPostprocessPrefab", ExecutionContext.Import);
    }

    private void OnPostprocessSpeedTree(GameObject speedTree)
    {
        Extract("AssetPostprocessor.OnPostprocessSpeedTree", ExecutionContext.Import);
    }

    private void OnPreprocessSpeedTree()
    {
        Extract("AssetPostprocessor.OnPreprocessSpeedTree", ExecutionContext.Import);
    }

    private void OnPostprocessTexture2DArray(Texture2DArray texture)
    {
        Extract("AssetPostprocessor.OnPostprocessTexture2DArray", ExecutionContext.Import);
    }

    private void OnPostprocessTexture3D(Texture3D texture)
    {
        Extract("AssetPostprocessor.OnPostprocessTexture3D", ExecutionContext.Import);
    }

    private void OnPreprocessCameraDescription(CameraDescription description, Camera camera, AnimationClip[] clipAnimations)
    {
        Extract("AssetPostprocessor.OnPreprocessCameraDescription", ExecutionContext.Import);
    }

    private void OnPreprocessLightDescription(LightDescription description, Light light, AnimationClip[] clipAnimations)
    {
        Extract("AssetPostprocessor.OnPreprocessLightDescription", ExecutionContext.Import);
    }

    private void OnPreprocessMaterialDescription(MaterialDescription description, Material material, AnimationClip[] clipAnimations)
    {
        Extract("AssetPostprocessor.OnPreprocessMaterialDescription", ExecutionContext.Import);
    }

    // ---------------------------------------------------------------- Export: high confidence

    public void OnPreprocessBuild(BuildReport report)
    {
        Extract("BuildPipeline.OnPreprocessBuild", ExecutionContext.Build);
    }

    public void OnProcessScene(Scene scene, BuildReport report)
    {
        Extract("BuildPipeline.OnProcessScene", ExecutionContext.Build);
    }

    public void OnPostprocessBuild(BuildReport report)
    {
        Extract("BuildPipeline.OnPostprocessBuild", ExecutionContext.Build);
    }
}

// OnFilterAssemblies is the 4th Unity export IMP from Table 6 (group 29) and was not instrumented
// at all in the previous version — it's a separate interface, not an AssetPostprocessor override.
public sealed class Alg1UnityAssemblyFilter : IFilterBuildAssemblies
{
    public int callbackOrder => 0;

    public string[] OnFilterAssemblies(BuildOptions buildOptions, string[] assemblies)
    {
        UnityEngine.Debug.Log("[Alg1Unity][Build] CONFIRMED BuildPipeline.OnFilterAssemblies");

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
                UnityEngine.Debug.Log($"[Alg1Unity][Build][BuildPipeline.OnFilterAssemblies] {className}.{method.Name}");
            }
        }

        return assemblies; // unmodified — this probe only observes, it doesn't filter anything out.
    }
}
#endif
