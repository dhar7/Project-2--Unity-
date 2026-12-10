"""
Real method signatures and safe stub bodies for Godot's five import/export extension-point
base classes, for the Algorithm 3 probing harness in this folder.

Every signature here was obtained empirically from the locally installed engine
(Godot v4.7.2.stable.official.ed1daf0bf) via:

    ClassDB.class_get_method_list(<class>, true)

run through a throwaway GDScript (`--headless --script`) during development -- not transcribed
from documentation or guessed. This is the ground truth Godot itself reports for what a
subclass must implement, which is exactly what `Override(f, Probe(...))` in Algorithm 3 needs
to produce a valid f' that the engine will actually accept and run.

Each method entry is (params, stub_body), where:
  - params: list of (name, gdscript_type_annotation) for the function's parameter list, in
    order (no type annotation on params is used, matching how GDScript resolves virtual
    overrides by name/arity rather than static parameter types).
  - stub_body: an indented GDScript body (as a single string) that is a SAFE, VALID
    implementation -- not "minimal nonsense" -- chosen so the engine can actually reach and
    invoke later-stage candidates (e.g. _get_recognized_extensions must return a real
    extension so Godot routes a file to this plugin at all).

Every method of a class is included, not only the ones in IMPGuard/imps_catalog.py's
candidate set -- Godot's engine requires several of these (e.g.
EditorExportPlatformExtension._get_platform_features) to be overridden unconditionally, and
the baseline must be valid regardless of which single method is being probed that run.
"""

from __future__ import annotations

from typing import Dict, List, Tuple

Params = List[Tuple[str, str]]
MethodTable = Dict[str, Tuple[Params, str]]


EDITOR_IMPORT_PLUGIN: MethodTable = {
    "_get_importer_name": ([], 'return "probe_importer"'),
    "_get_visible_name": ([], 'return "Probe Importer"'),
    "_get_preset_count": ([], "return 0"),
    "_get_preset_name": ([("preset_index", "int")], 'return "Default"'),
    "_get_recognized_extensions": ([], 'return PackedStringArray(["probeasset"])'),
    "_get_import_options": ([("path", "String"), ("preset_index", "int")], "return []"),
    "_get_save_extension": ([], 'return "res"'),
    "_get_resource_type": ([], 'return "Resource"'),
    "_get_priority": ([], "return 1.0"),
    "_get_import_order": ([], "return 0"),
    "_get_format_version": ([], "return 1"),
    "_get_option_visibility": ([("path", "String"), ("option_name", "StringName"), ("options", "Dictionary")], "return true"),
    "_import": (
        [("source_file", "String"), ("save_path", "String"), ("options", "Dictionary"),
         ("platform_variants", "Array"), ("gen_files", "Array")],
        'return ResourceSaver.save(Resource.new(), save_path + "." + _get_save_extension())',
    ),
    "_can_import_threaded": ([], "return false"),
}

EDITOR_SCENE_FORMAT_IMPORTER: MethodTable = {
    "_get_extensions": ([], 'return PackedStringArray(["probescene"])'),
    "_import_scene": ([("path", "String"), ("flags", "int"), ("options", "Dictionary")], "return Node.new()"),
    # Empirically confirmed via the real engine (see README): this one must be void --
    # "return null" here raises "A void function cannot return a value".
    "_get_import_options": ([("path", "String")], "pass"),
    # ...while this one must return something -- bare "pass" here raises
    # "Not all code paths return a value". ClassDB's ARG_NO_RETVAL for both looked identical
    # from the outside; only triggering the actual compiler disambiguated them.
    "_get_option_visibility": ([("path", "String"), ("for_animation", "bool"), ("option", "String")], "return true"),
}

EDITOR_SCENE_POST_IMPORT_PLUGIN: MethodTable = {
    "_get_internal_import_options": ([("category", "int")], "pass"),
    "_get_internal_option_visibility": ([("category", "int"), ("for_animation", "bool"), ("option", "String")], "return true"),
    "_get_internal_option_update_view_required": ([("category", "int"), ("option", "String")], "return true"),
    "_internal_process": ([("category", "int"), ("base_node", "Node"), ("node", "Node"), ("resource", "Resource")], "pass"),
    "_get_import_options": ([("path", "String")], "pass"),
    "_get_option_visibility": ([("path", "String"), ("for_animation", "bool"), ("option", "String")], "return true"),
    "_pre_process": ([("scene", "Node")], "pass"),
    "_post_process": ([("scene", "Node")], "pass"),
}

EDITOR_EXPORT_PLATFORM_EXTENSION: MethodTable = {
    "_get_preset_features": ([("preset", "EditorExportPreset")], "return PackedStringArray()"),
    "_is_executable": ([("path", "String")], "return false"),
    "_get_export_options": ([], "return []"),
    "_should_update_export_options": ([], "return false"),
    "_get_export_option_visibility": ([("preset", "EditorExportPreset"), ("option", "String")], "return true"),
    "_get_export_option_warning": ([("preset", "EditorExportPreset"), ("option", "StringName")], 'return ""'),
    "_get_os_name": ([], 'return "ProbeOS"'),
    "_get_name": ([], 'return "ProbePlatform"'),
    "_get_logo": ([], "return null"),
    "_poll_export": ([], "return false"),
    "_get_options_count": ([], "return 0"),
    "_get_options_tooltip": ([], 'return ""'),
    "_get_option_icon": ([("device", "int")], "return null"),
    "_get_option_label": ([("device", "int")], 'return ""'),
    "_get_option_tooltip": ([("device", "int")], 'return ""'),
    "_get_device_architecture": ([("device", "int")], 'return ""'),
    "_cleanup": ([], "pass"),
    "_run": ([("preset", "EditorExportPreset"), ("device", "int"), ("debug_flags", "int")], "return OK"),
    "_get_run_icon": ([], "return null"),
    "_can_export": ([("preset", "EditorExportPreset"), ("debug", "bool")], "return true"),
    "_has_valid_export_configuration": ([("preset", "EditorExportPreset"), ("debug", "bool")], "return true"),
    "_has_valid_project_configuration": ([("preset", "EditorExportPreset")], "return true"),
    "_get_binary_extensions": ([("preset", "EditorExportPreset")], 'return PackedStringArray(["bin"])'),
    "_export_project": (
        [("preset", "EditorExportPreset"), ("debug", "bool"), ("path", "String"), ("flags", "int")],
        # Each \n-separated line here is indented RELATIVE to the function body -- the
        # codegen (gdscript_codegen.render_class) adds exactly one function-body-level tab to
        # every line already, so a line nested inside "if f:" below needs its OWN one extra
        # tab, and "return OK" (a sibling of "if", always runs) needs none.
        'var f = FileAccess.open(path, FileAccess.WRITE)\nif f:\n\tf.store_string("probe-export")\nreturn OK',
    ),
    "_export_pack": ([("preset", "EditorExportPreset"), ("debug", "bool"), ("path", "String"), ("flags", "int")], "return OK"),
    "_export_zip": ([("preset", "EditorExportPreset"), ("debug", "bool"), ("path", "String"), ("flags", "int")], "return OK"),
    "_export_pack_patch": ([("preset", "EditorExportPreset"), ("debug", "bool"), ("path", "String"), ("patches", "PackedStringArray"), ("flags", "int")], "return OK"),
    "_export_zip_patch": ([("preset", "EditorExportPreset"), ("debug", "bool"), ("path", "String"), ("patches", "PackedStringArray"), ("flags", "int")], "return OK"),
    "_get_platform_features": ([], "return PackedStringArray()"),
    "_get_debug_protocol": ([], 'return ""'),
    "_initialize": ([], "pass"),
}

EDITOR_EXPORT_PLUGIN: MethodTable = {
    "_export_file": ([("path", "String"), ("type", "String"), ("features", "PackedStringArray")], "pass"),
    "_export_begin": ([("features", "PackedStringArray"), ("is_debug", "bool"), ("path", "String"), ("flags", "int")], "pass"),
    "_export_end": ([], "pass"),
    "_end_generate_apple_embedded_project": ([("path", "String"), ("will_build_archive", "bool")], "pass"),
    "_begin_customize_resources": ([("platform", "EditorExportPlatform"), ("features", "PackedStringArray")], "return false"),
    "_customize_resource": ([("resource", "Resource"), ("path", "String")], "return null"),
    "_begin_customize_scenes": ([("platform", "EditorExportPlatform"), ("features", "PackedStringArray")], "return false"),
    "_customize_scene": ([("scene", "Node"), ("path", "String")], "return null"),
    "_get_customization_configuration_hash": ([], "return 0"),
    "_end_customize_scenes": ([], "pass"),
    "_end_customize_resources": ([], "pass"),
    "_get_export_options": ([("platform", "EditorExportPlatform")], "return []"),
    "_get_export_options_overrides": ([("platform", "EditorExportPlatform")], "return {}"),
    "_should_update_export_options": ([("platform", "EditorExportPlatform")], "return false"),
    "_get_export_option_visibility": ([("platform", "EditorExportPlatform"), ("option", "String")], "return true"),
    "_get_export_option_warning": ([("platform", "EditorExportPlatform"), ("option", "String")], 'return ""'),
    "_get_export_features": ([("platform", "EditorExportPlatform"), ("debug", "bool")], "return PackedStringArray()"),
    "_get_name": ([], 'return "ProbeExportPlugin"'),
    "_supports_platform": ([("platform", "EditorExportPlatform")], "return true"),
    "_get_android_dependencies": ([("platform", "EditorExportPlatform"), ("debug", "bool")], "return PackedStringArray()"),
    "_get_android_dependencies_maven_repos": ([("platform", "EditorExportPlatform"), ("debug", "bool")], "return PackedStringArray()"),
    "_get_android_libraries": ([("platform", "EditorExportPlatform"), ("debug", "bool")], "return PackedStringArray()"),
    "_get_android_manifest_activity_element_contents": ([("platform", "EditorExportPlatform"), ("debug", "bool")], 'return ""'),
    "_get_android_manifest_application_element_contents": ([("platform", "EditorExportPlatform"), ("debug", "bool")], 'return ""'),
    "_get_android_manifest_element_contents": ([("platform", "EditorExportPlatform"), ("debug", "bool")], 'return ""'),
    "_update_android_prebuilt_manifest": ([("platform", "EditorExportPlatform"), ("manifest_data", "PackedByteArray")], "return manifest_data"),
}

CLASS_METHODS: Dict[str, MethodTable] = {
    "EditorImportPlugin": EDITOR_IMPORT_PLUGIN,
    "EditorSceneFormatImporter": EDITOR_SCENE_FORMAT_IMPORTER,
    "EditorScenePostImportPlugin": EDITOR_SCENE_POST_IMPORT_PLUGIN,
    "EditorExportPlatformExtension": EDITOR_EXPORT_PLATFORM_EXTENSION,
    "EditorExportPlugin": EDITOR_EXPORT_PLUGIN,
}
