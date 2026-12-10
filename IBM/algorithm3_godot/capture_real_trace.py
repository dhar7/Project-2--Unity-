from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from gdscript_codegen import render_class_with_trace_log
from probe_harness import GODOT_BIN, _PRESET_CFG, _add_dummy_exportable_content, _base_project_godot, _plugin_cfg, _write


def _collapse(lines: list[str]) -> list[str]:
    out: list[str] = []
    for line in lines:
        if not out or out[-1] != line:
            out.append(line)
    return out


def capture_import(project: Path, asset_names: list[str]) -> list[str]:
    log_path = project / "trace.log"
    _write(project / "project.godot", _base_project_godot())
    _write(project / "addons/probe/plugin.cfg", _plugin_cfg())
    _write(project / "addons/probe/importer.gd", render_class_with_trace_log("EditorImportPlugin", "TraceImporter", str(log_path)))
    _write(project / "addons/probe/sceneimporter.gd", render_class_with_trace_log("EditorSceneFormatImporter", "TraceSceneImporter", str(log_path)))
    _write(project / "addons/probe/postimport.gd", render_class_with_trace_log("EditorScenePostImportPlugin", "TracePostImport", str(log_path)))
    _write(
        project / "addons/probe/plugin.gd",
        "@tool\nextends EditorPlugin\n\nvar importer\nvar scene_importer\nvar post_import\n\n"
        "func _enter_tree():\n"
        "\timporter = TraceImporter.new()\n\tadd_import_plugin(importer)\n"
        "\tscene_importer = TraceSceneImporter.new()\n\tadd_scene_format_importer_plugin(scene_importer)\n"
        "\tpost_import = TracePostImport.new()\n\tadd_scene_post_import_plugin(post_import)\n\n"
        "func _exit_tree():\n"
        "\tif importer:\n\t\tremove_import_plugin(importer)\n\t\timporter = null\n"
        "\tif scene_importer:\n\t\tremove_scene_format_importer_plugin(scene_importer)\n\t\tscene_importer = null\n"
        "\tif post_import:\n\t\tremove_scene_post_import_plugin(post_import)\n\t\tpost_import = null\n",
    )
    if "probeasset" in asset_names:
        _write(project / "test_asset.probeasset", "probe content")
    if "probescene" in asset_names:
        _write(project / "test_scene.probescene", "probe scene content")
    subprocess.run(
        [GODOT_BIN, "--headless", "--editor", "--import", "--path", str(project)],
        capture_output=True, text=True, timeout=120,
    )
    if not log_path.exists():
        return []
    return _collapse(log_path.read_text(encoding="utf-8", errors="ignore").splitlines())


def capture_export(project: Path) -> list[str]:
    log_path = project / "trace.log"
    _write(project / "project.godot", _base_project_godot())
    _write(project / "addons/probe/plugin.cfg", _plugin_cfg())
    _write(project / "addons/probe/platform.gd", render_class_with_trace_log("EditorExportPlatformExtension", "TracePlatform", str(log_path)))
    _write(project / "addons/probe/export_plugin.gd", render_class_with_trace_log("EditorExportPlugin", "TraceExportPlugin", str(log_path)))
    _write(
        project / "addons/probe/plugin.gd",
        "@tool\nextends EditorPlugin\n\nvar platform\nvar export_plugin\n\n"
        "func _enter_tree():\n"
        "\tplatform = TracePlatform.new()\n\tadd_export_platform(platform)\n"
        "\texport_plugin = TraceExportPlugin.new()\n\tadd_export_plugin(export_plugin)\n\n"
        "func _exit_tree():\n"
        "\tif platform:\n\t\tremove_export_platform(platform)\n\t\tplatform = null\n"
        "\tif export_plugin:\n\t\tremove_export_plugin(export_plugin)\n\t\texport_plugin = null\n",
    )
    _write(project / "export_presets.cfg", _PRESET_CFG)
    _add_dummy_exportable_content(project)
    subprocess.run(
        [GODOT_BIN, "--headless", "--editor", "--export-release", "ProbePreset", str(project / "out.bin"), "--path", str(project)],
        capture_output=True, text=True, timeout=120,
    )
    if not log_path.exists():
        return []
    return _collapse(log_path.read_text(encoding="utf-8", errors="ignore").splitlines())


def main() -> None:
    context = sys.argv[1]
    variant = sys.argv[2] if len(sys.argv) > 2 else "both"
    project = Path(tempfile.mkdtemp(prefix="trace_godot_"))
    try:
        if context == "import":
            asset_names = {"asset": ["probeasset"], "scene": ["probescene"], "both": ["probeasset", "probescene"]}[variant]
            result = capture_import(project, asset_names)
        else:
            result = capture_export(project)
    finally:
        shutil.rmtree(project, ignore_errors=True)
    print(json.dumps(result))


if __name__ == "__main__":
    main()
