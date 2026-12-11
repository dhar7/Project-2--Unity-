"""
Algorithm 3 ("Custom Callback State Analysis"), implemented literally against the real, locally
installed Unity Editor (6000.0.32f1) -- not a simulation of it. See IBM/algorithm3_godot/
probe_harness.py for the same mechanism applied to Godot; this is the Unity counterpart.

    function CallbackAnalysis(Callbacks[], Context)
        Overrides <- []
        for each callback f in Callbacks do
            f' <- Override(f, Probe("Hello World")); tau <- TriggerPipeline(Context)
            if ProbeExecuted(f', tau): Overrides.add(f)
        end for
        return Overrides
    end function
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from csharp_codegen import render_asset_postprocessor, render_build_interface, render_scripted_importer
from signatures import ASSET_POSTPROCESSOR_METHODS, BUILD_INTERFACE_METHODS

HERE = Path(__file__).resolve().parent
FIXTURES = HERE / "fixtures"
UNITY_BIN = "/Applications/Unity/Hub/Editor/6000.0.32f1/Unity.app/Contents/MacOS/Unity"
RUN_TIMEOUT_SECONDS = 180

ASSET_FIXTURE_FILES = {
    "generic": "probe_texture.png",
    "texture": "probe_texture.png",
    "model": "probe_model.obj",
    "audio": "probe_audio.wav",
    "sprite": "probe_sprite_texture.png",
    "cubemap": "probe_cubemap_texture.png",
    "prefab": "probe_prefab.prefab",
    "speedtree": "probe_tree.spm",
    "model_rich": "probe_model_rich.dae",
    "model_legacy": "probe_model_legacy.obj",
    "texture_array": "probe_texture_array.png",
    "texture_volume": "probe_texture_volume.png",
}

ASSET_FIXTURE_COMPANIONS = {
    "model": ["probe_model.mtl"],
    "model_legacy": ["probe_model_legacy.mtl"],
}


@dataclass
class Candidate:
    engine: str  # always "unity" here
    class_name: str  # "AssetPostprocessor" | "ScriptedImporter" | the build interface name
    method_name: str
    context: str  # "import" | "build"

    @property
    def signature(self) -> str:
        return f"{self.class_name}.{self.method_name}"


@dataclass
class ProbeResult:
    candidate: Candidate
    probe_executed: bool
    stdout_tail: str
    error: Optional[str] = None


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _project_version() -> str:
    return "m_EditorVersion: 6000.0.32f1\nm_EditorVersionWithRevision: 6000.0.32f1 (0000000000)\n"


def _run_unity(project_dir: Path, extra_args: list[str]) -> tuple[int, str]:
    log_file = project_dir / "unity_run.log"
    cmd = [
        UNITY_BIN, "-batchmode", "-nographics", "-quit",
        "-projectPath", str(project_dir),
        "-logFile", str(log_file),
        *extra_args,
    ]
    try:
        completed = subprocess.run(cmd, capture_output=True, text=True, timeout=RUN_TIMEOUT_SECONDS)
        log_text = log_file.read_text(encoding="utf-8", errors="ignore") if log_file.exists() else ""
        return completed.returncode, (completed.stdout + completed.stderr + "\n--- logFile ---\n" + log_text)
    except subprocess.TimeoutExpired as error:
        log_text = log_file.read_text(encoding="utf-8", errors="ignore") if log_file.exists() else ""
        return -1, f"TIMEOUT after {RUN_TIMEOUT_SECONDS}s: {error}\n--- logFile ---\n{log_text}"


def _has_compile_error(output: str) -> Optional[str]:
    for line in output.splitlines():
        if "error CS" in line:
            return line.strip()
    return None


def trigger_pipeline_import_asset_postprocessor(candidate: Candidate) -> ProbeResult:
    project = Path(tempfile.mkdtemp(prefix="alg3_unity_import_"))
    sentinel = project / f"sentinel_{uuid.uuid4().hex}.txt"
    try:
        _write(project / "ProjectSettings/ProjectVersion.txt", _project_version())
        _, _, asset_kind = ASSET_POSTPROCESSOR_METHODS[candidate.method_name]
        fixture_name = ASSET_FIXTURE_FILES[asset_kind]
        _write(
            project / "Assets/Editor/Probe.cs",
            render_asset_postprocessor(candidate.method_name, str(sentinel), fixture_name=fixture_name),
        )
        shutil.copyfile(FIXTURES / fixture_name, project / "Assets" / fixture_name)
        for companion_name in ASSET_FIXTURE_COMPANIONS.get(asset_kind, []):
            shutil.copyfile(FIXTURES / companion_name, project / "Assets" / companion_name)

        returncode, output = _run_unity(project, [])
        probe_executed = sentinel.exists()
        error = _has_compile_error(output)
        return ProbeResult(candidate, probe_executed, output[-6000:], error)
    finally:
        shutil.rmtree(project, ignore_errors=True)


def trigger_pipeline_import_scripted_importer(candidate: Candidate) -> ProbeResult:
    project = Path(tempfile.mkdtemp(prefix="alg3_unity_import_si_"))
    sentinel = project / f"sentinel_{uuid.uuid4().hex}.txt"
    extension = "probeasset"
    try:
        _write(project / "ProjectSettings/ProjectVersion.txt", _project_version())
        _write(
            project / "Assets/Editor/Probe.cs",
            render_scripted_importer(str(sentinel), extension),
        )
        _write(project / f"Assets/test.{extension}", "probe content")

        returncode, output = _run_unity(project, [])
        probe_executed = sentinel.exists()
        error = _has_compile_error(output)
        return ProbeResult(candidate, probe_executed, output[-6000:], error)
    finally:
        shutil.rmtree(project, ignore_errors=True)


_BUILD_RUNNER_CS = """
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine.SceneManagement;

public static class ProbeBuildRunner
{
    public static void Run()
    {
        string scenePath = "Assets/ProbeScene.unity";
        var scene = EditorSceneManager.NewScene(NewSceneSetup.DefaultGameObjects, NewSceneMode.Single);
        EditorSceneManager.SaveScene(scene, scenePath);

        var buildPlayerOptions = new BuildPlayerOptions
        {
            scenes = new[] { scenePath },
            locationPathName = "Build/ProbeBuild.app",
            target = BuildTarget.StandaloneOSX,
            options = BuildOptions.None,
        };
        BuildPipeline.BuildPlayer(buildPlayerOptions);
    }
}
"""


def trigger_pipeline_build(candidate: Candidate) -> ProbeResult:
    project = Path(tempfile.mkdtemp(prefix="alg3_unity_build_"))
    sentinel = project / f"sentinel_{uuid.uuid4().hex}.txt"
    try:
        _write(project / "ProjectSettings/ProjectVersion.txt", _project_version())
        _write(
            project / "Assets/Editor/Probe.cs",
            render_build_interface(candidate.method_name, str(sentinel)),
        )
        _write(project / "Assets/Editor/ProbeBuildRunner.cs", _BUILD_RUNNER_CS)

        returncode, output = _run_unity(
            project, ["-executeMethod", "ProbeBuildRunner.Run"]
        )
        probe_executed = sentinel.exists()
        error = _has_compile_error(output)
        return ProbeResult(candidate, probe_executed, output[-6000:], error)
    finally:
        shutil.rmtree(project, ignore_errors=True)


def trigger_pipeline(candidate: Candidate) -> ProbeResult:
    if candidate.context == "import":
        if candidate.class_name == "ScriptedImporter":
            return trigger_pipeline_import_scripted_importer(candidate)
        return trigger_pipeline_import_asset_postprocessor(candidate)
    return trigger_pipeline_build(candidate)


def callback_analysis(candidates: list[Candidate]) -> list[ProbeResult]:
    """CallbackAnalysis(Callbacks[], Context) -- Algorithm 3, verbatim (context carried per
    Candidate here since Unity's import/build triggers are structurally different calls)."""
    return [trigger_pipeline(c) for c in candidates]
