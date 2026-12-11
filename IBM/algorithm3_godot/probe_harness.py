"""
Algorithm 3 ("Custom Callback State Analysis"), implemented literally against the real, locally
installed Godot editor (v4.7.2) -- not a simulation of it.

    function CallbackAnalysis(Callbacks[], Context)
        Overrides <- []
        for each callback f in Callbacks do
            f' <- Override(f, Probe("Hello World")); tau <- TriggerPipeline(Context)
            if ProbeExecuted(f', tau): Overrides.add(f)
        end for
        return Overrides
    end function

Mapping onto this module, per candidate f = (class_name, method_name):
    f'              -> gdscript_codegen.render_class(...), a complete subclass of class_name
                       with every method safely stubbed except method_name, which is the probe
    TriggerPipeline -> _run_godot(...): a real `godot --headless --editor ...` subprocess run
                       against a freshly generated, self-contained test project
    tau             -> the test project's resulting filesystem state after that run
    ProbeExecuted   -> whether the sentinel file f''s probe body writes actually exists
                       afterward, i.e. whether the engine actually called this override
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
import uuid
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

from gdscript_codegen import render_class

GODOT_BIN = "godot"
RUN_TIMEOUT_SECONDS = 60

IMPORT_CLASSES = {
    "EditorImportPlugin": "import_plugin",
    "EditorSceneFormatImporter": "scene_format_importer",
    "EditorScenePostImportPlugin": "scene_post_import_plugin",
}
EXPORT_CLASSES = {
    "EditorExportPlatformExtension": "export_platform_extension",
    "EditorExportPlugin": "export_plugin",
}


@dataclass
class Candidate:
    engine: str  # always "godot" here
    class_name: str
    method_name: str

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


def _run_godot(project_dir: Path, extra_args: List[str], timeout: int = RUN_TIMEOUT_SECONDS) -> tuple[int, str]:
    cmd = [GODOT_BIN, "--headless", "--editor", "--path", str(project_dir), *extra_args]
    try:
        completed = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout
        )
        return completed.returncode, completed.stdout + completed.stderr
    except subprocess.TimeoutExpired as error:
        return -1, f"TIMEOUT after {timeout}s: {error}"


def _base_project_godot(extra_sections: str = "") -> str:
    return (
        'config_version=5\n\n[application]\nconfig/name="probe"\n\n'
        '[editor_plugins]\nenabled=PackedStringArray("res://addons/probe/plugin.cfg")\n'
        + extra_sections
    )


def _plugin_cfg() -> str:
    return (
        "[plugin]\nname=\"Probe\"\ndescription=\"Algorithm 3 probe\"\n"
        "author=\"IBM/algorithm3_godot\"\nversion=\"1.0\"\nscript=\"plugin.gd\"\n"
    )


def _probe_import_plugin(project: Path, candidate: Candidate, sentinel: Path) -> None:
    _write(project / "project.godot", _base_project_godot())
    _write(project / "addons/probe/plugin.cfg", _plugin_cfg())
    _write(
        project / "addons/probe/importer.gd",
        render_class("EditorImportPlugin", "ProbeImporter", candidate.method_name, str(sentinel)),
    )
    _write(
        project / "addons/probe/plugin.gd",
        "@tool\nextends EditorPlugin\n\nvar importer\n\n"
        "func _enter_tree():\n\timporter = ProbeImporter.new()\n\tadd_import_plugin(importer)\n\n"
        "func _exit_tree():\n\tif importer:\n\t\tremove_import_plugin(importer)\n\t\timporter = null\n",
    )
    _write(project / "test_asset.probeasset", "probe content")


def _probe_scene_format_importer(project: Path, candidate: Candidate, sentinel: Path) -> None:
    _write(project / "project.godot", _base_project_godot())
    _write(project / "addons/probe/plugin.cfg", _plugin_cfg())
    _write(
        project / "addons/probe/importer.gd",
        render_class("EditorSceneFormatImporter", "ProbeSceneImporter", candidate.method_name, str(sentinel)),
    )
    _write(
        project / "addons/probe/plugin.gd",
        "@tool\nextends EditorPlugin\n\nvar importer\n\n"
        "func _enter_tree():\n\timporter = ProbeSceneImporter.new()\n\tadd_scene_format_importer_plugin(importer)\n\n"
        "func _exit_tree():\n\tif importer:\n\t\tremove_scene_format_importer_plugin(importer)\n\t\timporter = null\n",
    )
    _write(project / "test_scene.probescene", "probe scene content")


def _probe_scene_post_import_plugin(project: Path, candidate: Candidate, sentinel: Path) -> None:
    _write(project / "project.godot", _base_project_godot())
    _write(project / "addons/probe/plugin.cfg", _plugin_cfg())
    # A baseline (non-probed) EditorSceneFormatImporter is required so SOME scene actually gets
    # imported from test_scene.probescene; the post-import plugin then runs on its result
    # regardless of which importer produced it, per Godot's documented post-import pipeline.
    _write(
        project / "addons/probe/base_importer.gd",
        render_class("EditorSceneFormatImporter", "BaselineSceneImporter", None, str(sentinel)),
    )
    _write(
        project / "addons/probe/postimport.gd",
        render_class("EditorScenePostImportPlugin", "ProbePostImport", candidate.method_name, str(sentinel)),
    )
    _write(
        project / "addons/probe/plugin.gd",
        "@tool\nextends EditorPlugin\n\nvar importer\nvar postimport\n\n"
        "func _enter_tree():\n"
        "\timporter = BaselineSceneImporter.new()\n\tadd_scene_format_importer_plugin(importer)\n"
        "\tpostimport = ProbePostImport.new()\n\tadd_scene_post_import_plugin(postimport)\n\n"
        "func _exit_tree():\n"
        "\tif importer:\n\t\tremove_scene_format_importer_plugin(importer)\n\t\timporter = null\n"
        "\tif postimport:\n\t\tremove_scene_post_import_plugin(postimport)\n\t\tpostimport = null\n",
    )
    _write(project / "test_scene.probescene", "probe scene content")


_PRESET_CFG = (
    '[preset.0]\n\nname="ProbePreset"\nplatform="ProbePlatform"\nrunnable=true\n'
    'advanced_options=false\ndedicated_server=false\nexport_filter="all_resources"\n'
    'include_filter=""\nexclude_filter=""\nexport_path=""\nencryption_include_filters=""\n'
    'encryption_exclude_filters=""\nencrypt_pck=false\nencrypt_directory=false\n'
    "script_export_mode=1\n\n[preset.0.options]\n"
)

# A minimal real scene, so the export has actual content to walk -- an empty project (addons/
# folder only) gives EditorExportPlugin's per-resource/per-scene hooks (_export_file,
# _begin_customize_resources, _customize_scene, ...) nothing to fire on at all.
_DUMMY_SCENE_TSCN = (
    '[gd_scene format=3]\n\n[node name="Main" type="Node"]\n'
)

_DUMMY_RESOURCE_TRES = (
    '[gd_resource type="Resource" format=3]\n\n[resource]\n'
)


def _add_dummy_exportable_content(project: Path) -> None:
    _write(project / "main.tscn", _DUMMY_SCENE_TSCN)
    _write(project / "main.tres", _DUMMY_RESOURCE_TRES)
    _write(
        project / "project.godot",
        'config_version=5\n\n[application]\nconfig/name="probe"\n'
        'run/main_scene="res://main.tscn"\n\n'
        '[editor_plugins]\nenabled=PackedStringArray("res://addons/probe/plugin.cfg")\n',
    )


def _probe_export_platform_extension(project: Path, candidate: Candidate, sentinel: Path) -> None:
    _write(project / "project.godot", _base_project_godot())
    _write(project / "addons/probe/plugin.cfg", _plugin_cfg())
    _write(
        project / "addons/probe/platform.gd",
        render_class("EditorExportPlatformExtension", "ProbePlatform", candidate.method_name, str(sentinel)),
    )
    _write(
        project / "addons/probe/plugin.gd",
        "@tool\nextends EditorPlugin\n\nvar platform\n\n"
        "func _enter_tree():\n\tplatform = ProbePlatform.new()\n\tadd_export_platform(platform)\n\n"
        "func _exit_tree():\n\tif platform:\n\t\tremove_export_platform(platform)\n\t\tplatform = null\n",
    )
    _write(project / "export_presets.cfg", _PRESET_CFG)
    _add_dummy_exportable_content(project)


def _probe_export_plugin(project: Path, candidate: Candidate, sentinel: Path) -> None:
    _write(project / "project.godot", _base_project_godot())
    _write(project / "addons/probe/plugin.cfg", _plugin_cfg())
    # A baseline (non-probed) platform is required for ANY export to run at all; the export
    # plugin under test is attached to it via _supports_platform() returning true.
    _write(
        project / "addons/probe/platform.gd",
        render_class("EditorExportPlatformExtension", "ProbePlatform", None, str(sentinel)),
    )
    _write(
        project / "addons/probe/export_plugin.gd",
        render_class("EditorExportPlugin", "ProbeExportPlugin", candidate.method_name, str(sentinel)),
    )
    _write(
        project / "addons/probe/plugin.gd",
        "@tool\nextends EditorPlugin\n\nvar platform\nvar export_plugin\n\n"
        "func _enter_tree():\n"
        "\tplatform = ProbePlatform.new()\n\tadd_export_platform(platform)\n"
        "\texport_plugin = ProbeExportPlugin.new()\n\tadd_export_plugin(export_plugin)\n\n"
        "func _exit_tree():\n"
        "\tif platform:\n\t\tremove_export_platform(platform)\n\t\tplatform = null\n"
        "\tif export_plugin:\n\t\tremove_export_plugin(export_plugin)\n\t\texport_plugin = null\n",
    )
    _write(project / "export_presets.cfg", _PRESET_CFG)
    _add_dummy_exportable_content(project)


_IMPORT_PROJECT_BUILDERS = {
    "EditorImportPlugin": _probe_import_plugin,
    "EditorSceneFormatImporter": _probe_scene_format_importer,
    "EditorScenePostImportPlugin": _probe_scene_post_import_plugin,
}
_EXPORT_PROJECT_BUILDERS = {
    "EditorExportPlatformExtension": _probe_export_platform_extension,
    "EditorExportPlugin": _probe_export_plugin,
}

_ANDROID_METHODS = {"_get_android_dependencies", "_get_android_libraries"}
_PACK_METHODS = {"_export_pack": ".pck", "_export_zip": ".zip"}
_PATCH_METHODS = {"_export_pack_patch": ".pck", "_export_zip_patch": ".zip"}

_EXPORT_TEMPLATES_DIR = Path.home() / "Library/Application Support/Godot/export_templates"


def _godot_template_identifier() -> str:
    completed = subprocess.run([GODOT_BIN, "--version"], capture_output=True, text=True, timeout=30)
    parts = completed.stdout.strip().split(".")
    identifier_parts = []
    for part in parts:
        identifier_parts.append(part)
        if not part.isdigit():
            break
    return ".".join(identifier_parts)


def _install_android_build_template(project: Path) -> bool:
    identifier = _godot_template_identifier()
    source_zip = _EXPORT_TEMPLATES_DIR / identifier / "android_source.zip"
    if not source_zip.exists():
        return False
    android_dir = project / "android"
    android_dir.mkdir(parents=True, exist_ok=True)
    _write(android_dir / ".build_version", identifier + "\n")
    build_dir = android_dir / "build"
    build_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(source_zip) as archive:
        archive.extractall(build_dir)
    (build_dir / ".gdignore").touch()
    gradlew = build_dir / "gradlew"
    if gradlew.exists():
        gradlew.chmod(gradlew.stat().st_mode | 0o111)
    return True


def _probe_export_plugin_android(project: Path, candidate: Candidate, sentinel: Path) -> bool:
    _write(
        project / "project.godot",
        'config_version=5\n\n[application]\nconfig/name="probe"\n'
        'run/main_scene="res://main.tscn"\n\n'
        '[editor_plugins]\nenabled=PackedStringArray("res://addons/probe/plugin.cfg")\n\n'
        '[rendering]\n\ntextures/vram_compression/import_etc2_astc=true\n',
    )
    _write(project / "main.tscn", _DUMMY_SCENE_TSCN)
    _write(project / "addons/probe/plugin.cfg", _plugin_cfg())
    _write(
        project / "addons/probe/platform.gd",
        render_class("EditorExportPlatformExtension", "ProbePlatform", None, str(sentinel)),
    )
    _write(
        project / "addons/probe/export_plugin.gd",
        render_class("EditorExportPlugin", "ProbeExportPlugin", candidate.method_name, str(sentinel)),
    )
    _write(
        project / "addons/probe/plugin.gd",
        "@tool\nextends EditorPlugin\n\nvar export_plugin\n\n"
        "func _enter_tree():\n"
        "\texport_plugin = ProbeExportPlugin.new()\n\tadd_export_plugin(export_plugin)\n\n"
        "func _exit_tree():\n"
        "\tif export_plugin:\n\t\tremove_export_plugin(export_plugin)\n\t\texport_plugin = null\n",
    )
    _write(
        project / "export_presets.cfg",
        '[preset.0]\n\nname="AndroidPreset"\nplatform="Android"\nrunnable=true\n'
        'advanced_options=false\ndedicated_server=false\nexport_filter="all_resources"\n'
        'include_filter=""\nexclude_filter=""\nexport_path=""\nencryption_include_filters=""\n'
        'encryption_exclude_filters=""\nencrypt_pck=false\nencrypt_directory=false\n'
        "script_export_mode=1\n\n[preset.0.options]\n\n"
        'gradle_build/use_gradle_build=true\ngradle_build/export_format=0\n'
        'gradle_build/min_sdk=""\ngradle_build/target_sdk=""\n'
        'version/code=1\nversion/name="1.0"\npackage/unique_name="org.probe.test"\n'
        'package/name="probe"\npackage/signed=true\n',
    )
    return _install_android_build_template(project)


def _probe_patch_baseline_pack(project: Path, ext: str, sentinel: Path) -> None:
    _write(project / "project.godot", _base_project_godot())
    _write(project / "addons/probe/plugin.cfg", _plugin_cfg())
    platform_source = render_class("EditorExportPlatformExtension", "ProbePlatform", None, str(sentinel))
    platform_source = platform_source.replace(
        "func _export_pack(preset, debug, path, flags):\n\treturn OK",
        "func _export_pack(preset, debug, path, flags):\n\treturn save_pack(preset, debug, path).result",
    )
    platform_source = platform_source.replace(
        "func _export_zip(preset, debug, path, flags):\n\treturn OK",
        "func _export_zip(preset, debug, path, flags):\n\treturn save_zip(preset, debug, path).result",
    )
    _write(project / "addons/probe/platform.gd", platform_source)
    _write(
        project / "addons/probe/plugin.gd",
        "@tool\nextends EditorPlugin\n\nvar platform\n\n"
        "func _enter_tree():\n\tplatform = ProbePlatform.new()\n\tadd_export_platform(platform)\n\n"
        "func _exit_tree():\n\tif platform:\n\t\tremove_export_platform(platform)\n\t\tplatform = null\n",
    )
    _write(project / "export_presets.cfg", _PRESET_CFG)
    _add_dummy_exportable_content(project)


def trigger_pipeline_import(candidate: Candidate) -> ProbeResult:
    """tau <- TriggerPipeline(IMPORT) for one import-side candidate."""
    builder = _IMPORT_PROJECT_BUILDERS[candidate.class_name]
    project = Path(tempfile.mkdtemp(prefix="alg3_import_"))
    sentinel = project / f"sentinel_{uuid.uuid4().hex}.txt"
    try:
        builder(project, candidate, sentinel)
        returncode, output = _run_godot(project, ["--import"])
        probe_executed = sentinel.exists()
        error = None
        if "SCRIPT ERROR" in output or "Parse Error" in output:
            error = "script error reported (see stdout_tail)"
        return ProbeResult(candidate, probe_executed, output[-4000:], error)
    finally:
        shutil.rmtree(project, ignore_errors=True)


def trigger_pipeline_export(candidate: Candidate) -> ProbeResult:
    """tau <- TriggerPipeline(BUILD) for one export-side candidate."""
    project = Path(tempfile.mkdtemp(prefix="alg3_export_"))
    sentinel = project / f"sentinel_{uuid.uuid4().hex}.txt"
    try:
        if candidate.method_name in _ANDROID_METHODS:
            if not _probe_export_plugin_android(project, candidate, sentinel):
                return ProbeResult(candidate, False, "", "android build template not installed")
            out_apk = project / "out.apk"
            returncode, output = _run_godot(
                project, ["--export-debug", "AndroidPreset", str(out_apk)], timeout=900
            )
        elif candidate.method_name in _PACK_METHODS:
            builder = _EXPORT_PROJECT_BUILDERS[candidate.class_name]
            builder(project, candidate, sentinel)
            out_path = project / ("out" + _PACK_METHODS[candidate.method_name])
            returncode, output = _run_godot(project, ["--export-pack", "ProbePreset", str(out_path)])
        elif candidate.method_name in _PATCH_METHODS:
            builder = _EXPORT_PROJECT_BUILDERS[candidate.class_name]
            ext = _PATCH_METHODS[candidate.method_name]
            baseline_project = Path(tempfile.mkdtemp(prefix="alg3_export_patch_baseline_"))
            baseline = baseline_project / ("baseline" + ext)
            try:
                _probe_patch_baseline_pack(baseline_project, ext, baseline_project / "unused_sentinel.txt")
                baseline_rc, baseline_output = _run_godot(
                    baseline_project, ["--export-pack", "ProbePreset", str(baseline)]
                )
                if baseline_rc != 0 or not baseline.exists():
                    return ProbeResult(candidate, False, baseline_output[-4000:], "baseline patch pack failed")
                builder(project, candidate, sentinel)
                out_path = project / ("out_patch" + ext)
                returncode, output = _run_godot(
                    project, ["--export-patch", "ProbePreset", "--patches", str(baseline), str(out_path)]
                )
            finally:
                shutil.rmtree(baseline_project, ignore_errors=True)
        else:
            builder = _EXPORT_PROJECT_BUILDERS[candidate.class_name]
            builder(project, candidate, sentinel)
            out_bin = project / "out.bin"
            returncode, output = _run_godot(project, ["--export-release", "ProbePreset", str(out_bin)])
        probe_executed = sentinel.exists()
        error = None
        if "SCRIPT ERROR" in output or "Parse Error" in output:
            error = "script error reported (see stdout_tail)"
        return ProbeResult(candidate, probe_executed, output[-4000:], error)
    finally:
        shutil.rmtree(project, ignore_errors=True)


def callback_analysis(candidates: List[Candidate], context: str) -> List[ProbeResult]:
    """CallbackAnalysis(Callbacks[], Context) -- Algorithm 3, verbatim.

    context: "import" or "build" (export). Returns one ProbeResult per candidate; the
    confirmed Overrides[] is [r.candidate for r in results if r.probe_executed].
    """
    trigger = trigger_pipeline_import if context == "import" else trigger_pipeline_export
    return [trigger(candidate) for candidate in candidates]
