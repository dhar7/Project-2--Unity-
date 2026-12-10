\
"""
IMP signature catalog extracted from Tables 1, 6, 7 of the paper (Unity/UE5) and
from Program Analysis/alg2.gd's IMP_DATABASE (Godot), which is the repo's
Algorithm 2 structural-recovery implementation and matches Godot's 18 import +
35 export ground truth from Table 1 exactly.

Each entry:
- engine: unity | ue5 | godot
- phase: import | build | export | launch
- imp: identifier (Class.Method)
- required_all: ALL of these substrings must appear in the file
- required_any: at least ONE of these substrings must appear in the file (can be empty)
- regex_mode: "all" or "any" (whether all regexes must match, or any one)
- regexes: patterns to confirm (method definition / key usage)
- file_extensions: scanned extensions

These signatures are intentionally conservative and explainable.
"""

from __future__ import annotations

import re
from typing import Dict, List, Any

def catalog() -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []

    # --------------------
    # Unity (Table 6) — AssetPostprocessor callbacks, all 24 entries (group "Import", IDs 1-25
    # minus the separately-handled ScriptedImporter.OnImportAsset at ID 6)
    # --------------------
    unity_assetpost = [
        "OnPostprocessAllAssets",
        "OnPreprocessAsset",
        "OnPreprocessTexture",
        "OnPostprocessTexture",
        "OnPreprocessModel",
        "OnPostprocessModel",
        "OnPostprocessMaterial",
        "OnPreprocessAnimation",
        "OnPostprocessAnimation",
        "OnPreprocessAudio",
        "OnPostprocessAudio",
        "OnPreprocessSprites",
        "OnPostprocessSprites",
        "OnPostprocessCubemap",
        "OnAssignMaterialModel",
        "OnPostprocessMeshHierarchy",
        "OnPostprocessPrefab",
        "OnPostprocessSpeedTree",
        "OnPostprocessTexture2DArray",
        "OnPostprocessTexture3D",
        "OnPreprocessCameraDescription",
        "OnPreprocessLightDescription",
        "OnPreprocessMaterialDescription",
        "OnPreprocessSpeedTree",
    ]
    for m in unity_assetpost:
        out.append({
            "engine": "unity",
            "phase": "import",
            "imp": f"AssetPostprocessor.{m}",
            "required_all": [m],
            "required_any": ["AssetPostprocessor"],
            "regex_mode": "any",
            "regexes": [
                # method definition (static or instance)
                rf"\b(?:public|private|protected|internal)?\s*(?:static\s+)?(?:void|int|bool|string)\s+{re.escape(m)}\s*\(",
            ],
            "file_extensions": [".cs"],
        })

    # Table 6, ID 6: ScriptedImporter.OnImportAsset() — import-time IMP, distinct class
    # from AssetPostprocessor.
    out.append({
        "engine": "unity",
        "phase": "import",
        "imp": "ScriptedImporter.OnImportAsset()",
        "required_all": ["OnImportAsset"],
        "required_any": ["ScriptedImporter"],
        "regex_mode": "all",
        "regexes": [
            r"\bScriptedImporter\b",
            r"\b(?:public|private|protected|internal)?\s*(?:override\s+)?void\s+OnImportAsset\s*\(",
        ],
        "file_extensions": [".cs"],
    })

    # Unity build-time IMPs (Table 6, group "Export", IDs 26-29 — all 4 entries)
    unity_build = [
        ("OnPreprocessBuild", ["IPreprocessBuild", "IPreprocessBuildWithReport", "BuildReport", "UnityEditor.Build"]),
        ("OnProcessScene", ["IProcessScene", "IProcessSceneWithReport", "UnityEditor.Build", "Scene"]),
        ("OnPostprocessBuild", ["IPostprocessBuild", "IPostprocessBuildWithReport", "BuildReport", "UnityEditor.Build"]),
    ]
    for m, hints in unity_build:
        out.append({
            "engine": "unity",
            "phase": "build",
            "imp": f"BuildPipeline.{m}",
            "required_all": [m],
            "required_any": hints,
            "regex_mode": "any",
            "regexes": [
                rf"\b(?:public|private|protected|internal)?\s*(?:void|int)\s+{re.escape(m)}\s*\(",
            ],
            "file_extensions": [".cs"],
        })

    # Table 6, ID 29: BuildPipeline.OnFilterAssemblies() via IFilterBuildAssemblies.
    out.append({
        "engine": "unity",
        "phase": "build",
        "imp": "BuildPipeline.OnFilterAssemblies()",
        "required_all": ["OnFilterAssemblies"],
        "required_any": ["IFilterBuildAssemblies", "BuildOptions"],
        "regex_mode": "any",
        "regexes": [
            rf"\b(?:public|private|protected|internal)?\s*string\s*\[\s*\]\s+OnFilterAssemblies\s*\(",
        ],
        "file_extensions": [".cs"],
    })

    # --------------------
    # UE5 (Table 7) — import delegates, group "Import", IDs 30-32 (true positives)
    # --------------------
    ue_import = [
        "OnAssetPostImport",
        "OnAssetReimport",
        "OnAssetPreImport",
    ]
    for m in ue_import:
        out.append({
            "engine": "ue5",
            "phase": "import",
            "imp": f"FEditorDelegates.{m}",
            "required_all": [m],
            "required_any": ["FEditorDelegates"],
            "regex_mode": "any",
            "regexes": [
                rf"\bFEditorDelegates\s*::\s*{re.escape(m)}\b",
                rf"\bFEditorDelegates\b.*\b{re.escape(m)}\b",
            ],
            "file_extensions": [".h", ".hpp", ".cpp", ".cc", ".cxx"],
        })

    # Table 7, ID 33: UImportSubsystem.OnAssetPostLODImport() — distinct class from
    # FEditorDelegates.
    out.append({
        "engine": "ue5",
        "phase": "import",
        "imp": "UImportSubsystem.OnAssetPostLODImport()",
        "required_all": ["OnAssetPostLODImport"],
        "required_any": ["UImportSubsystem"],
        "regex_mode": "any",
        "regexes": [
            rf"\bUImportSubsystem\s*::\s*OnAssetPostLODImport\b",
            rf"\bUImportSubsystem\b.*\bOnAssetPostLODImport\b",
        ],
        "file_extensions": [".h", ".hpp", ".cpp", ".cc", ".cxx"],
    })

    # UE5 build-time (Table 7, group "Export", IDs 34-35 — both entries)
    out.append({
        "engine": "ue5",
        "phase": "build",
        "imp": "UBT.PreBuildSteps",
        "required_all": ["PreBuildSteps"],
        "required_any": [],
        "regex_mode": "any",
        "regexes": [
            r"\"PreBuildSteps\"\s*:",
            r"\bPreBuildSteps\b",
        ],
        "file_extensions": [".uproject", ".uplugin", ".cs", ".target.cs", ".build.cs", ".txt", ".json"],
    })
    out.append({
        "engine": "ue5",
        "phase": "build",
        "imp": "UBT.PostBuildSteps",
        "required_all": ["PostBuildSteps"],
        "required_any": [],
        "regex_mode": "any",
        "regexes": [
            r"\"PostBuildSteps\"\s*:",
            r"\bPostBuildSteps\b",
        ],
        "file_extensions": [".uproject", ".uplugin", ".cs", ".target.cs", ".build.cs", ".txt", ".json"],
    })

    # --------------------
    # Godot — import-time, all 18 ground-truth IMPs (matches the IMP_DATABASE in
    # Program Analysis/alg2.gd, the Algorithm 2 structural recovery that achieves
    # 100%/100% precision/recall on Godot's 18 import + 35 export ground truth).
    # --------------------
    godot_import_imps = [
        ("EditorImportPlugin", "_get_import_options"),
        ("EditorImportPlugin", "_get_priority"),
        ("EditorImportPlugin", "_get_resource_type"),
        ("EditorImportPlugin", "_get_save_extension"),
        ("EditorImportPlugin", "_import"),
        ("EditorImportPlugin", "_get_format_version"),
        ("EditorImportPlugin", "_get_import_order"),
        ("EditorImportPlugin", "_get_importer_name"),
        ("EditorImportPlugin", "_can_import_threaded"),
        ("EditorImportPlugin", "_get_recognized_extensions"),
        ("EditorSceneFormatImporter", "_get_import_options"),
        ("EditorSceneFormatImporter", "_import_scene"),
        ("EditorSceneFormatImporter", "_get_extensions"),
        ("EditorScenePostImportPlugin", "_get_import_options"),
        ("EditorScenePostImportPlugin", "_get_internal_import_options"),
        ("EditorScenePostImportPlugin", "_internal_process"),
        ("EditorScenePostImportPlugin", "_post_process"),
        ("EditorScenePostImportPlugin", "_pre_process"),
    ]
    for cls, m in godot_import_imps:
        out.append({
            "engine": "godot",
            "phase": "import",
            "imp": f"{cls}.{m}",
            "required_all": [m],
            "required_any": [cls],
            "regex_mode": "all",
            "regexes": [
                rf"extends\s+{re.escape(cls)}",
                rf"\bfunc\s+{re.escape(m)}\s*\(",
            ],
            "file_extensions": [".gd", ".gdscript"],
        })

    # Godot — export-time, 34 of the 35 ground-truth IMPs (the 35th, GDExtension's
    # entry_symbol, is handled separately below since it lives in a .gdextension file,
    # not GDScript). Matches the IMP_DATABASE in Program Analysis/alg2.gd.
    godot_export_imps = [
        ("EditorExportPlatformExtension", "_cleanup"),
        ("EditorExportPlatformExtension", "_export_pack"),
        ("EditorExportPlatformExtension", "_get_platform_features"),
        ("EditorExportPlatformExtension", "_get_preset_features"),
        ("EditorExportPlatformExtension", "_get_options_count"),
        ("EditorExportPlatformExtension", "_get_name"),
        ("EditorExportPlatformExtension", "_get_export_options"),
        ("EditorExportPlatformExtension", "_should_update_export_options"),
        ("EditorExportPlatformExtension", "_poll_export"),
        ("EditorExportPlatformExtension", "_export_pack_patch"),
        ("EditorExportPlatformExtension", "_export_project"),
        ("EditorExportPlatformExtension", "_export_zip"),
        ("EditorExportPlatformExtension", "_export_zip_patch"),
        ("EditorExportPlatformExtension", "_can_export"),
        ("EditorExportPlugin", "_begin_customize_resources"),
        ("EditorExportPlugin", "_begin_customize_scenes"),
        ("EditorExportPlugin", "_export_begin"),
        ("EditorExportPlugin", "_export_end"),
        ("EditorExportPlugin", "_export_file"),
        ("EditorExportPlugin", "_get_export_features"),
        ("EditorExportPlugin", "_get_export_options"),
        ("EditorExportPlugin", "_should_update_export_options"),
        ("EditorExportPlugin", "_get_name"),
        ("EditorExportPlugin", "_supports_platform"),
        ("EditorExportPlugin", "_get_customization_configuration_hash"),
        ("EditorExportPlugin", "_customize_resource"),
        ("EditorExportPlugin", "_customize_scene"),
        ("EditorExportPlugin", "_end_customize_resources"),
        ("EditorExportPlugin", "_end_customize_scenes"),
        ("EditorExportPlugin", "_get_export_options_overrides"),
        ("EditorExportPlugin", "_get_android_dependencies"),
        ("EditorExportPlugin", "_get_android_libraries"),
        ("EditorExportPlugin", "_get_export_option_visibility"),
        ("EditorExportPlugin", "_get_export_option_warning"),
    ]
    for cls, m in godot_export_imps:
        out.append({
            "engine": "godot",
            "phase": "export",
            "imp": f"{cls}.{m}",
            "required_all": [m],
            "required_any": [cls],
            "regex_mode": "all",
            "regexes": [
                rf"extends\s+{re.escape(cls)}",
                rf"\bfunc\s+{re.escape(m)}\s*\(",
            ],
            "file_extensions": [".gd", ".gdscript"],
        })

    # Godot launch-time IMP (Table 1): entry_symbol in .gdextension
    out.append({
        "engine": "godot",
        "phase": "launch",
        "imp": "GDExtension.entry_symbol",
        "required_all": ["entry_symbol"],
        "required_any": [],
        "regex_mode": "any",
        "regexes": [
            r"\bentry_symbol\b",
        ],
        "file_extensions": [".gdextension"],
    })

    return out

# Suspicious sinks (very conservative; used only to flag packages for manual review).
SUSPICIOUS_PATTERNS = {
    "unity": [
        r"\bSystem\.Diagnostics\.Process\.Start\b",
        r"\bProcess\.Start\b",
        r"\bSystem\.Net\.Http\.HttpClient\b",
        r"\bSystem\.Net\.WebClient\b",
        r"\bUnityWebRequest\b",
        r"\bFile\.Write(AllText|AllBytes|Text|Bytes)\b",
        r"\bFile\.Delete\b",
        r"\bDirectory\.Delete\b",
        r"\bConvert\.FromBase64String\b",
    ],
    "ue5": [
        r"\bFPlatformProcess::CreateProc\b",
        r"\bFPlatformProcess::ExecProcess\b",
        r"\bIHttpRequest\b",
        r"\bFHttpModule\b",
        r"\bsystem\s*\(",
        r"\bCreateFile\b",
        r"\bWinExec\b",
    ],
    "godot": [
        r"\bOS\.execute\b",
        r"\bOS\.create_process\b",
        r"\bHTTPClient\b",
        r"\bHTTPRequest\b",
        r"\bFileAccess\.open\b",
        r"\bDirAccess\.open\b",
        r"\bMarshalls\.base64_to_raw\b",
    ],
}
