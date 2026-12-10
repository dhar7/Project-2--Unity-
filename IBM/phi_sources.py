"""
Per-engine instantiation of the state-abstraction function phi_k (see ibm_builder.py for the
generic, engine-agnostic FSM construction this feeds into).

phi_k : f -> S has two kinds of entries, and this file is explicit about which is which for
every single mapping it produces:

1. S_Callback / S_PreBuild / S_PostBuild membership (the "Externally Overridable Callbacks"
   boxes in Figure 2) comes from IMPGuard/imps_catalog.py -- NOT retyped here. That file is
   the repo's one hand-maintained catalog of the paper's Table 1/6/7 ground-truth IMPs, already
   verified (see IMPGuard's own tests) to total 25+4 Unity / 4+2 UE5 / 18+35 Godot = 88,
   matching the paper exactly. Re-typing that list a second time here would recreate the exact
   three-copies-of-the-same-list drift problem this repo already had and fixed once (imps_catalog
   .py vs Program Analysis/alg2.gd); importing it keeps a single source of truth.

2. The non-callback state markers (S_Parse, S_Convert, S_Serialize, S_Ready, and the
   non-callback part of S_PreBuild/S_Compile/S_PostBuild/S_Artifact) are NOT in any table --
   the paper deliberately never enumerates concrete signatures for these states (Appendix B/C:
   they "process... without exposing user-overridable callbacks"). The only place the paper
   gives concrete names for them at all is Figure 2's edge labels, which is why those labels
   are reproduced verbatim below for Unity and UE5 (the figure shows a "Unity-token/UE5-token"
   pair on every import-pipeline edge). Figure 2 does not name Godot, and this repo has no
   checked-out Godot engine source tree to verify Godot's internal, non-overridable function
   names against -- so Godot's non-callback markers below are explicitly representative
   placeholders, clearly marked as such, not literal engine source names.

See README.md for the full provenance table and the reasoning behind the PreBuild/PostBuild
split for build-time IMPs (Figure 2b only shows two "Externally Overridable Callbacks" boxes,
one per sub-state, so each build IMP has to be assigned to one; the assignment here follows the
paper's own Section 6.1 functional classification -- the "Class" column of Tables 6/7 --
rather than guessing).
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Dict

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "IMPGuard"))
from imps_catalog import catalog as _imp_catalog  # noqa: E402

S_PARSE = "S_Parse"
S_CONVERT = "S_Convert"
S_CALLBACK = "S_Callback"
S_SERIALIZE = "S_Serialize"
S_READY = "S_Ready"

S_PREBUILD = "S_PreBuild"
S_COMPILE = "S_Compile"
S_POSTBUILD = "S_PostBuild"
S_ARTIFACT = "S_Artifact"

# Table 6/7's own "Class" column (Section 6.1's functional taxonomy), transcribed from the
# paper, decides PreBuild vs. PostBuild placement for each Unity/UE5 build IMP below -- not a
# guess from the method name. "Orchestration" IMPs that run before BuildPipeline.BuildPlayer()/
# UnrealBuildTool.Build() (setup) go to S_PreBuild; "Orchestration" IMPs that run after
# Compilation Success (cleanup) and all "Packaging" IMPs (select dependencies, customize build
# content, generate artifacts -- all post-compile concerns per Section 6.1's own definition) go
# to S_PostBuild. This still only decides *placement*; the IMP list itself still comes only
# from imps_catalog.py.
_BUILD_IMP_STATE = {
    "BuildPipeline.OnPreprocessBuild": S_PREBUILD,      # Table 6 ID 26, Orchestration (setup)
    "BuildPipeline.OnProcessScene": S_POSTBUILD,        # Table 6 ID 27, Packaging
    "BuildPipeline.OnPostprocessBuild": S_POSTBUILD,    # Table 6 ID 28, Orchestration (cleanup)
    "BuildPipeline.OnFilterAssemblies()": S_POSTBUILD,  # Table 6 ID 29, Packaging
    "UBT.PreBuildSteps": S_PREBUILD,                    # Table 7 ID 34, Orchestration (setup)
    "UBT.PostBuildSteps": S_POSTBUILD,                  # Table 7 ID 35, Orchestration (cleanup)
}

# Figure 2a's import-pipeline edge labels, verbatim, split on "/" into
# (Unity token, UE5 token). The figure pairs them in this exact order on every labeled edge.
#
# One edge in Figure 2a -- S_Callback -> S_Serialize -- is the single edge in either diagram
# that carries NO label at all (every other edge, in both the import and build pipelines, has
# one). The paper gives no observable signature for entering S_Serialize anywhere else either
# (Appendix B describes it only narratively: "the engine writes the internal representation to
# its cache or library database"). Without a labeled marker, S_Serialize would simply never
# appear in any derived canonical path -- silently dropping a state the paper's own formal
# P_IMPORT = {S_Parse, S_Convert, S_Callbacks, S_Serialize, S_Ready} explicitly includes. Rather
# than let that happen quietly, the entry below is an explicitly-labeled representative marker
# (not a Figure 2 label -- there isn't one) so the state stays constructible; it is excluded
# from the Unity/UE5 token split above specifically because it is not Figure-2-verbatim like
# the rest of this table.
_FIGURE2A_EDGE_LABELS = [
    # (unity_token, ue5_token, state_the_token_marks_entry_into)
    ("AssetDatabase.Refresh()", "AssetDatabase.Refresh()", S_PARSE),
    ("GetAssetImporter()", "FactoryCanImport()", S_CONVERT),
    ("OnImportAsset()", "FactoryCreateFile()", S_CALLBACK),
    ("SetDirty()", "ForceSerialize()", S_PARSE),  # loop-back edge, S_Callback -> S_Parse
    ("AssetDatabase.SaveAssets()", "SavePackage()", S_READY),
]

_SERIALIZE_ENTRY_MARKER = {
    "unity": "Unity.InternalEditorUtility.SerializeAsset() [representative, unlabeled in Figure 2]",
    "ue5": "UE5.FAssetRegistryModule.AssetCreated() [representative, unlabeled in Figure 2]",
}

# Figure 2b's build-pipeline edge labels. None of them are "/"-split in the figure; the
# left-hand label ("BuildPipeline.BuildPlayer()") is literally Unity's real API, so this repo
# treats Figure 2b as Unity-sourced and derives the UE5 analogue from Program Analysis/
# BuildProbe/README.md, which already documents UE5's real out-of-process build trigger
# (UnrealBuildTool / RunUAT BuildCookRun) for this exact transition.
_FIGURE2B_EDGE_LABELS = [
    ("BuildPipeline.BuildPlayer()", "UnrealBuildTool.Build()", S_COMPILE),
    ("Compilation Success", "Compilation Success", S_POSTBUILD),
    ("Success", "Success", S_ARTIFACT),
]

# Godot has no engine checkout in this repo to verify internal, non-overridable function names
# against, and Figure 2 does not name Godot at all. These are explicitly representative
# placeholders built from Godot's known public API (the same API already used elsewhere in this
# repo, e.g. Program Analysis/alg1godot.gd's ResourceSaver.save call) -- NOT literal engine
# source identifiers, and NOT a claim that this is what the paper's (missing from our copy of
# the PDF) Table 8/9 Godot source-based recovery actually found.
_GODOT_IMPORT_MARKERS = {
    "Godot.EditorFileSystem.scan() [representative]": S_PARSE,
    "Godot.ResourceFormatImporter.get_importer_by_extension() [representative]": S_CONVERT,
    # ResourceSaver.save() is the actual serialization call -- see Program Analysis/alg1godot.gd,
    # which calls it directly inside the plugin's own _import() override -- so it marks entry
    # into S_Serialize, not S_Ready.
    "Godot.ResourceSaver.save() [representative]": S_SERIALIZE,
    "Godot.EditorFileSystem._register_imported_file() [representative]": S_READY,
}
_GODOT_BUILD_MARKERS = {
    "Godot.EditorExportPlatform.export_project() [representative]": S_COMPILE,
    "Godot.pck_write_complete() [representative]": S_ARTIFACT,
}


def _callback_signatures(engine: str, phase: str) -> list[str]:
    return [entry["imp"] for entry in _imp_catalog() if entry["engine"] == engine and entry["phase"] == phase]


def build_phi(engine: str, context: str) -> Dict[str, str]:
    """Build phi_k for one (engine, context) pair.

    engine: "unity" | "ue5" | "godot"
    context: "import" | "build"
    """
    phi: Dict[str, str] = {}

    if context == "import":
        if engine == "unity":
            for unity_token, _ue5_token, state in _FIGURE2A_EDGE_LABELS:
                phi[unity_token] = state
            phi[_SERIALIZE_ENTRY_MARKER["unity"]] = S_SERIALIZE
        elif engine == "ue5":
            for _unity_token, ue5_token, state in _FIGURE2A_EDGE_LABELS:
                phi[ue5_token] = state
            phi[_SERIALIZE_ENTRY_MARKER["ue5"]] = S_SERIALIZE
        elif engine == "godot":
            phi.update(_GODOT_IMPORT_MARKERS)
        else:
            raise ValueError(f"unknown engine: {engine}")

        for signature in _callback_signatures(engine, "import"):
            phi[signature] = S_CALLBACK
        # Godot's launch-time entry_symbol IMP (the 35th export-group entry in Table 1) is an
        # import-adjacent, zero-interaction execution point in the paper's own framing (it fires
        # the moment the package/extension is loaded); IMPGuard files it under phase "launch".
        if engine == "godot":
            for signature in _callback_signatures(engine, "launch"):
                phi[signature] = S_CALLBACK

    elif context == "build":
        if engine == "unity":
            for unity_token, _ue5_token, state in _FIGURE2B_EDGE_LABELS:
                phi[unity_token] = state
        elif engine == "ue5":
            for _unity_token, ue5_token, state in _FIGURE2B_EDGE_LABELS:
                phi[ue5_token] = state
        elif engine == "godot":
            phi.update(_GODOT_BUILD_MARKERS)
        else:
            raise ValueError(f"unknown engine: {engine}")

        if engine == "godot":
            # Godot's 34 non-entry_symbol export IMPs aren't individually classified by a
            # Table-6/7-style "Class" column anywhere in the paper (that classification was
            # only given for Unity/UE5); without that evidence, splitting them between two
            # sub-states would be a guess, so all of them are placed in S_PostBuild, Godot's
            # single export/packaging stage, matching how Section 5 describes export as one
            # undivided phase for Godot.
            for signature in _callback_signatures(engine, "export"):
                phi[signature] = S_POSTBUILD
        else:
            for signature in _callback_signatures(engine, "build"):
                phi[signature] = _BUILD_IMP_STATE[signature]
    else:
        raise ValueError(f"unknown context: {context}")

    return phi
