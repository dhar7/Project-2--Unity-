from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ALG1_SOURCE = HERE.parent.parent / "Program Analysis" / "alg1unity.cs"
ALG1_SCRIPTED_IMPORTER_SOURCE = HERE.parent.parent / "Program Analysis" / "Alg1ScriptedImporterProbe.cs"
FIXTURES = HERE / "fixtures"
UNITY_BIN = "/Applications/Unity/Hub/Editor/6000.0.32f1/Unity.app/Contents/MacOS/Unity"

_BUILD_RUNNER_CS = """
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine.SceneManagement;

public static class TraceBuildRunner
{
    public static void Run()
    {
        string scenePath = "Assets/TraceScene.unity";
        var scene = EditorSceneManager.NewScene(NewSceneSetup.DefaultGameObjects, NewSceneMode.Single);
        EditorSceneManager.SaveScene(scene, scenePath);

        var buildPlayerOptions = new BuildPlayerOptions
        {
            scenes = new[] { scenePath },
            locationPathName = "Build/TraceBuild.app",
            target = BuildTarget.StandaloneOSX,
            options = BuildOptions.None,
        };
        BuildPipeline.BuildPlayer(buildPlayerOptions);
    }
}
"""


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _collapse(lines: list[str]) -> list[str]:
    out: list[str] = []
    for line in lines:
        if not out or out[-1] != line:
            out.append(line)
    return out


def _base_project(project: Path) -> None:
    _write(project / "ProjectSettings/ProjectVersion.txt", "m_EditorVersion: 6000.0.32f1\nm_EditorVersionWithRevision: 6000.0.32f1 (0000000000)\n")
    (project / "Assets/Editor").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ALG1_SOURCE, project / "Assets/Editor/alg1unity.cs")
    shutil.copyfile(ALG1_SCRIPTED_IMPORTER_SOURCE, project / "Assets/Editor/Alg1ScriptedImporterProbe.cs")


def _parse_confirmed(log_text: str) -> list[str]:
    return [m.group(1) for m in re.finditer(r"CONFIRMED ([A-Za-z0-9_.]+)", log_text)]


def capture_import(project: Path, asset_names: list[str]) -> list[str]:
    _base_project(project)
    for name in asset_names:
        shutil.copyfile(FIXTURES / name, project / "Assets" / name)
    log_path = project / "log.txt"
    subprocess.run(
        [UNITY_BIN, "-batchmode", "-nographics", "-quit", "-projectPath", str(project), "-logFile", str(log_path)],
        capture_output=True, text=True, timeout=300,
    )
    if not log_path.exists():
        return []
    return _collapse(_parse_confirmed(log_path.read_text(encoding="utf-8", errors="ignore")))


def capture_build(project: Path) -> list[str]:
    _base_project(project)
    shutil.copyfile(FIXTURES / "probe_texture.png", project / "Assets" / "probe_texture.png")
    _write(project / "Assets/Editor/TraceBuildRunner.cs", _BUILD_RUNNER_CS)
    log_path = project / "build_log.txt"
    subprocess.run(
        [UNITY_BIN, "-batchmode", "-nographics", "-quit", "-projectPath", str(project), "-executeMethod", "TraceBuildRunner.Run", "-logFile", str(log_path)],
        capture_output=True, text=True, timeout=300,
    )
    if not log_path.exists():
        return []
    confirmed = _collapse(_parse_confirmed(log_path.read_text(encoding="utf-8", errors="ignore")))
    return [c for c in confirmed if c.startswith("BuildPipeline.")]


def main() -> None:
    context = sys.argv[1]
    variant = sys.argv[2] if len(sys.argv) > 2 else "rich"
    project = Path(tempfile.mkdtemp(prefix="trace_unity_"))
    try:
        if context == "import":
            asset_names = {
                "rich": [
                    "probe_texture.png", "probe_model.obj", "probe_model.mtl", "probe_audio.wav",
                    "probe_sprite_texture.png", "probe_cubemap_texture.png", "probe_prefab.prefab",
                    "probe_tree.spm", "probe_model_rich.dae", "probe_model_legacy.obj",
                    "probe_model_legacy.mtl", "probe_scripted.alg1probe",
                    "probe_texture_array.png", "probe_texture_volume.png",
                ],
                "texture": ["probe_texture.png"],
            }[variant]
            result = capture_import(project, asset_names)
        else:
            result = capture_build(project)
    finally:
        shutil.rmtree(project, ignore_errors=True)
    print(json.dumps(result))


if __name__ == "__main__":
    main()
