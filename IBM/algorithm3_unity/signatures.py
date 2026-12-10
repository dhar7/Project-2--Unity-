"""
Real method signatures for Unity's AssetPostprocessor/ScriptedImporter import hooks and
BuildPipeline build-time interfaces, for the Algorithm 3 probing harness in this folder.

Unlike Godot's GDVIRTUAL-based classes (IBM/algorithm3_godot), Unity's AssetPostprocessor
callbacks are duck-typed by naming convention, not declared virtual methods a subclass must
implement in full: Unity's AssetPostprocessingManager reflects over all AssetPostprocessor
subclasses in the project and invokes whichever of these methods happen to be present, by
name. This means Override(f, Probe(...)) for Unity is simpler than for Godot -- f' is a class
containing JUST the one candidate method, with no "stub every other method" step required.

Each entry is (params, kind, asset_kind), where:
  - params: the parameter list exactly as Unity's real callback signature expects (types only
    matter for overload resolution on methods like OnPostprocessTexture(Texture2D) --
    AssetPostprocessor calls are matched by name+arity+types via reflection).
  - kind: "static_void" | "instance_void" | "instance_return" (whether the probe method is
    static, and whether it must return a value Unity consumes, e.g. OnAssignMaterialModel).
  - asset_kind: which dummy fixture asset (see fixtures/) is needed to make Unity's importer
    actually walk this code path at all: "generic" (any asset import), "texture", "model",
    "audio", or "scripted_importer" (handled specially -- its own class/extension, not a bare
    AssetPostprocessor method).

Signatures for the 24 AssetPostprocessor methods were taken from Program Analysis/
alg1unity.cs, which itself separates them into a "high confidence" group and a "verify
signature" group (its own comment headers) -- i.e. that file's author did not claim the second
group was empirically validated either. This harness is exactly how that validation gets done:
every signature here gets compiled and run against the real local Unity Editor
(6000.0.32f1), and any mismatch is corrected from the compiler's own error, the same way
IBM/algorithm3_godot's signatures.py was built. See README.md for which ones needed a fix and
which asset fixtures (fixtures/) could/couldn't actually exercise each candidate.
"""

from __future__ import annotations

from typing import Dict, List, Tuple

Params = List[Tuple[str, str]]
# name -> (params, kind, asset_kind)
Entry = Tuple[Params, str, str]

ASSET_POSTPROCESSOR_METHODS: Dict[str, Entry] = {
    "OnPostprocessAllAssets": (
        [("importedAssets", "string[]"), ("deletedAssets", "string[]"),
         ("movedAssets", "string[]"), ("movedFromAssetPaths", "string[]")],
        "static_void", "generic",
    ),
    "OnPreprocessAsset": ([], "instance_void", "generic"),
    "OnPreprocessTexture": ([], "instance_void", "texture"),
    "OnPostprocessTexture": ([("texture", "Texture2D")], "instance_void", "texture"),
    "OnPreprocessModel": ([], "instance_void", "model"),
    "OnPostprocessModel": ([("g", "GameObject")], "instance_void", "model"),
    "OnPostprocessMaterial": ([("material", "Material")], "instance_void", "model"),
    "OnPreprocessAnimation": ([], "instance_void", "model"),
    "OnPostprocessAnimation": ([("root", "GameObject"), ("clip", "AnimationClip")], "instance_void", "model"),
    "OnPreprocessAudio": ([], "instance_void", "audio"),
    "OnPostprocessAudio": ([("clip", "AudioClip")], "instance_void", "audio"),
    "OnPostprocessCubemap": ([("texture", "Cubemap")], "instance_void", "texture"),
    "OnPreprocessSprites": ([], "instance_void", "texture"),
    "OnPostprocessSprites": ([("texture", "Texture2D"), ("sprites", "Sprite[]")], "instance_void", "texture"),
    "OnAssignMaterialModel": ([("material", "Material"), ("renderer", "Renderer")], "instance_return_material", "model"),
    "OnPostprocessMeshHierarchy": ([("root", "GameObject")], "instance_void", "model"),
    "OnPostprocessPrefab": ([("prefab", "GameObject")], "instance_void", "model"),
    "OnPostprocessSpeedTree": ([("speedTree", "GameObject")], "instance_void", "model"),
    "OnPreprocessSpeedTree": ([], "instance_void", "model"),
    "OnPostprocessTexture2DArray": ([("texture", "Texture2DArray"), ("sourceTextures", "Texture2D[]")], "instance_void", "texture"),
    "OnPostprocessTexture3D": ([("texture", "Texture3D"), ("sourceTextures", "Texture2D[]")], "instance_void", "texture"),
    "OnPreprocessCameraDescription": ([("importer", "ModelImporter"), ("camera", "Camera"), ("clipAnimations", "AnimationClip[]")], "instance_void", "model"),
    "OnPreprocessLightDescription": ([("importer", "ModelImporter"), ("light", "Light"), ("clipAnimations", "AnimationClip[]")], "instance_void", "model"),
    "OnPreprocessMaterialDescription": ([("description", "MaterialDescription"), ("material", "Material"), ("clipAnimations", "AnimationClip[]")], "instance_void", "model"),
}

# (interface, method, params, return_type, extra_members)
BUILD_INTERFACE_METHODS: Dict[str, dict] = {
    "OnPreprocessBuild": {
        "interface": "IPreprocessBuildWithReport",
        "params": [("report", "BuildReport")],
        "return_type": "void",
    },
    "OnProcessScene": {
        "interface": "IProcessSceneWithReport",
        "params": [("scene", "Scene"), ("report", "BuildReport")],
        "return_type": "void",
    },
    "OnPostprocessBuild": {
        "interface": "IPostprocessBuildWithReport",
        "params": [("report", "BuildReport")],
        "return_type": "void",
    },
    "OnFilterAssemblies": {
        "interface": "IFilterBuildAssemblies",
        "params": [("buildOptions", "BuildOptions"), ("assemblies", "string[]")],
        "return_type": "string[]",
    },
}
