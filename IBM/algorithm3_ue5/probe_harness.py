"""
Algorithm 3 ("Custom Callback State Analysis"), implemented literally against the real, locally
installed Unreal Engine 5.6 editor -- not a simulation of it. See IBM/algorithm3_godot/
probe_harness.py for the same mechanism applied to Godot, and IBM/algorithm3_unity/ for Unity.

    function CallbackAnalysis(Callbacks[], Context)
        Overrides <- []
        for each callback f in Callbacks do
            f' <- Override(f, Probe("Hello World")); tau <- TriggerPipeline(Context)
            if ProbeExecuted(f', tau): Overrides.add(f)
        end for
        return Overrides
    end function

Build-context candidates (UBT.PreBuildSteps/PostBuildSteps) each get their own real
TriggerPipeline run -- a .uplugin with just that one step configured, and an actual
UnrealBuildTool compile of the project via Engine/Build/BatchFiles/Mac/Build.sh.

Import-context candidates (FEditorDelegates::OnAssetPreImport/OnAssetPostImport/OnAssetReimport,
UImportSubsystem::OnAssetPostLODImport) are C++ delegate bindings, not overridable virtuals or
duck-typed callbacks like Godot/Unity's candidates -- binding one doesn't preclude binding the
others, and a fresh engine-module C++ compile is far slower than Godot's GDScript or Unity's C#.
So all four are bound in ONE compiled plugin module (see plugin_template/Source/ProbeModule/
ProbeModule.cpp) and exercised by a single TriggerPipeline run (one asset import + one
reimport), with each delegate's own sentinel file independently confirming that candidate. This
is a deliberate, documented efficiency adaptation -- not a methodological shortcut: each
candidate is still its own override with its own independent probe and its own pass/fail
evidence; only the compile step (not the per-candidate check) is shared. See README.md.
"""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Optional

HERE = Path(__file__).resolve().parent
PLUGIN_TEMPLATE = HERE / "plugin_template"
FIXTURES = HERE / "fixtures"

UE_ROOT = "/Users/Shared/Epic Games/UE_5.6"
BUILD_SH = f"{UE_ROOT}/Engine/Build/BatchFiles/Mac/Build.sh"
UNREAL_EDITOR_CMD = f"{UE_ROOT}/Engine/Binaries/Mac/UnrealEditor-Cmd"
BUILD_TIMEOUT_SECONDS = 1200
RUN_TIMEOUT_SECONDS = 600

BUILD_STEP_CANDIDATES = {
    "PreBuildSteps": "UBT.PreBuildSteps",
    "PostBuildSteps": "UBT.PostBuildSteps",
}

IMPORT_DELEGATE_ENV_VARS = {
    "FEditorDelegates.OnAssetPreImport": "ALG3_SENTINEL_ONASSETPREIMPORT",
    "FEditorDelegates.OnAssetPostImport": "ALG3_SENTINEL_ONASSETPOSTIMPORT",
    "FEditorDelegates.OnAssetReimport": "ALG3_SENTINEL_ONASSETREIMPORT",
    "UImportSubsystem.OnAssetPostLODImport": "ALG3_SENTINEL_ONASSETPOSTLODIMPORT",
}


@dataclass
class ProbeResult:
    signature: str
    probe_executed: bool
    stdout_tail: str
    error: Optional[str] = None


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _uproject(plugin_name: str) -> str:
    return (
        "{\n"
        '  "FileVersion": 3,\n'
        '  "EngineAssociation": "5.6",\n'
        '  "Category": "",\n'
        '  "Description": "",\n'
        '  "Plugins": [\n'
        f'    {{ "Name": "{plugin_name}", "Enabled": true }}\n'
        "  ]\n"
        "}\n"
    )


def _run(cmd: list[str], timeout: int, env: Optional[Dict[str, str]] = None) -> tuple[int, str]:
    try:
        completed = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env)
        return completed.returncode, completed.stdout + completed.stderr
    except subprocess.TimeoutExpired as error:
        partial_out = (error.stdout or b"")
        partial_err = (error.stderr or b"")
        if isinstance(partial_out, bytes):
            partial_out = partial_out.decode("utf-8", errors="ignore")
        if isinstance(partial_err, bytes):
            partial_err = partial_err.decode("utf-8", errors="ignore")
        return -1, f"TIMEOUT after {timeout}s\n--- partial stdout ---\n{partial_out}\n--- partial stderr ---\n{partial_err}"


def trigger_pipeline_build_step(step_name: str, project: Path) -> ProbeResult:
    """TriggerPipeline(BUILD) for UBT.PreBuildSteps / UBT.PostBuildSteps: a real UBT compile of
    a project whose only plugin has exactly the one step under test configured."""
    signature = BUILD_STEP_CANDIDATES[step_name]
    sentinel = project / "sentinel.txt"
    sentinel.unlink(missing_ok=True)

    _write(project / "ProbeProj.uproject", _uproject("ProbePlugin"))
    uplugin_body = {
        "FileVersion": 3,
        "Version": 1,
        "VersionName": "1.0",
        "FriendlyName": "ProbePlugin",
        "Description": "Algorithm 3 probe",
        "Category": "Other",
        "CreatedBy": "",
        "CreatedByURL": "",
        "DocsURL": "",
        "MarketplaceURL": "",
        "SupportURL": "",
        "CanContainContent": False,
        "IsBetaVersion": False,
        "IsExperimentalVersion": False,
        "Installed": False,
        step_name: {"Mac": [f'/bin/bash -c \'echo "Hello World" > "{sentinel}"\'']},
    }
    import json as _json
    _write(project / "Plugins/ProbePlugin/ProbePlugin.uplugin", _json.dumps(uplugin_body, indent=2))

    cmd = [BUILD_SH, "UnrealEditor", "Mac", "Development", f"-Project={project / 'ProbeProj.uproject'}"]
    returncode, output = _run(cmd, BUILD_TIMEOUT_SECONDS)
    probe_executed = sentinel.exists()
    error = "build failed" if returncode != 0 and not probe_executed else None
    return ProbeResult(signature, probe_executed, output[-6000:], error)


def trigger_pipeline_import_delegates(project: Path) -> Dict[str, ProbeResult]:
    """TriggerPipeline(IMPORT) for all four FEditorDelegates/UImportSubsystem candidates at
    once: compile ProbeModule into the project, then run the import+reimport commandlet with
    each candidate's sentinel path set via environment variable."""
    _write(project / "ProbeProj.uproject", _uproject("ProbeModule"))
    shutil.copytree(PLUGIN_TEMPLATE, project / "Plugins/ProbeModule", dirs_exist_ok=True)

    sentinels = {sig: project / f"sentinel_{env.lower()}.txt" for sig, env in IMPORT_DELEGATE_ENV_VARS.items()}
    for path in sentinels.values():
        path.unlink(missing_ok=True)

    build_cmd = [BUILD_SH, "UnrealEditor", "Mac", "Development", f"-Project={project / 'ProbeProj.uproject'}"]
    build_rc, build_output = _run(build_cmd, BUILD_TIMEOUT_SECONDS)
    if build_rc != 0:
        return {
            sig: ProbeResult(sig, False, build_output[-6000:], "plugin module failed to compile")
            for sig in IMPORT_DELEGATE_ENV_VARS
        }

    fixture_src = FIXTURES / "probe_texture.png"
    mesh_fixture_src = FIXTURES / "probe_mesh.fbx"
    import os
    env = dict(os.environ)
    for sig, env_var in IMPORT_DELEGATE_ENV_VARS.items():
        env[env_var] = str(sentinels[sig])
    env["ALG3_IMPORT_SOURCE_PATH"] = str(fixture_src)
    env["ALG3_IMPORT_DEST_PATH"] = "/Game/ProbeImported"
    env["ALG3_IMPORT_MESH_PATH"] = str(mesh_fixture_src)
    env["ALG3_IMPORT_MESH_DEST_PATH"] = "/Game/ProbeImportedMesh"

    log_file = project / "run.log"
    run_cmd = [
        UNREAL_EDITOR_CMD, str(project / "ProbeProj.uproject"),
        "-run=ProbeImport", "-unattended", "-nopause", "-nosplash",
        "-nullrhi", "-nosound", f"-abslog={log_file}",
    ]
    run_rc, run_output = _run(run_cmd, RUN_TIMEOUT_SECONDS, env=env)
    log_text = log_file.read_text(encoding="utf-8", errors="ignore") if log_file.exists() else ""

    results = {}
    for sig, sentinel in sentinels.items():
        tail = (build_output + "\n---run stdout---\n" + run_output + "\n---run log---\n" + log_text)[-8000:]
        results[sig] = ProbeResult(sig, sentinel.exists(), tail)
    return results
