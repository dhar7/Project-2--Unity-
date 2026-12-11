from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

from probe_harness import BUILD_SH, FIXTURES, PLUGIN_TEMPLATE, UNREAL_EDITOR_CMD, _run, _uproject, _write


def _collapse(lines: list[str]) -> list[str]:
    out: list[str] = []
    for line in lines:
        if not out or out[-1] != line:
            out.append(line)
    return out


def capture_import(project: Path) -> list[str]:
    _write(project / "ProbeProj.uproject", _uproject("ProbeModule"))
    shutil.copytree(PLUGIN_TEMPLATE, project / "Plugins/ProbeModule", dirs_exist_ok=True)
    build_rc, build_output = _run(
        [BUILD_SH, "UnrealEditor", "Mac", "Development", f"-Project={project / 'ProbeProj.uproject'}"],
        1200,
    )
    if build_rc != 0:
        return []

    log_path = project / "trace.log"
    env = dict(os.environ)
    env["ALG3_TRACE_LOG"] = str(log_path)
    env["ALG3_IMPORT_SOURCE_PATH"] = str(FIXTURES / "probe_texture.png")
    env["ALG3_IMPORT_DEST_PATH"] = "/Game/TraceImported"
    env["ALG3_IMPORT_MESH_PATH"] = str(FIXTURES / "probe_mesh.fbx")
    env["ALG3_IMPORT_MESH_DEST_PATH"] = "/Game/TraceImportedMesh"
    run_log = project / "run.log"
    run_cmd = [
        UNREAL_EDITOR_CMD, str(project / "ProbeProj.uproject"),
        "-run=ProbeImport", "-unattended", "-nopause", "-nosplash",
        "-nullrhi", "-nosound", f"-abslog={run_log}",
    ]
    _run(run_cmd, 300, env=env)
    if not log_path.exists():
        return []
    return _collapse(log_path.read_text(encoding="utf-8", errors="ignore").splitlines())


_TRACE_BUILD_UPLUGIN = """{{
  "FileVersion": 3,
  "Version": 1,
  "VersionName": "1.0",
  "FriendlyName": "TracePlugin",
  "Description": "real trace capture",
  "Category": "Other",
  "CreatedBy": "",
  "CreatedByURL": "",
  "DocsURL": "",
  "MarketplaceURL": "",
  "SupportURL": "",
  "CanContainContent": false,
  "IsBetaVersion": false,
  "IsExperimentalVersion": false,
  "Installed": false,
  "PreBuildSteps": {{
    "Mac": [ "/bin/bash -c 'echo UBT.PreBuildSteps >> \\"{log_path}\\"'" ]
  }},
  "PostBuildSteps": {{
    "Mac": [ "/bin/bash -c 'echo UBT.PostBuildSteps >> \\"{log_path}\\"'" ]
  }}
}}
"""


def capture_build(project: Path) -> list[str]:
    log_path = project / "trace.log"
    _write(project / "ProbeProj.uproject", _uproject("TracePlugin"))
    _write(project / "Plugins/TracePlugin/TracePlugin.uplugin", _TRACE_BUILD_UPLUGIN.format(log_path=log_path))
    build_rc, build_output = _run(
        [BUILD_SH, "UnrealEditor", "Mac", "Development", f"-Project={project / 'ProbeProj.uproject'}"],
        1200,
    )
    if not log_path.exists():
        return []
    return _collapse(log_path.read_text(encoding="utf-8", errors="ignore").splitlines())


def main() -> None:
    context = sys.argv[1]
    project = Path(tempfile.mkdtemp(prefix="trace_ue5_"))
    try:
        result = capture_import(project) if context == "import" else capture_build(project)
    finally:
        shutil.rmtree(project, ignore_errors=True)
    print(json.dumps(result))


if __name__ == "__main__":
    main()
