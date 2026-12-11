"""
Generates f' = Override(f, Probe("Hello World")) as a complete, loadable C# Editor script, for
Unity's AssetPostprocessor hooks and BuildPipeline interfaces.

Unlike Godot (IBM/algorithm3_godot), there is no "stub every other method" step: Unity's
AssetPostprocessor dispatch is duck-typed by method name, so a class containing only the one
candidate method is already a complete, valid f'.
"""

from __future__ import annotations

from signatures import ASSET_POSTPROCESSOR_METHODS, BUILD_INTERFACE_METHODS

_SETUP_METHODS = {
    "OnPreprocessSprites": ("OnPreprocessTexture", [
        "var ti = (TextureImporter)assetImporter;",
        "ti.textureType = TextureImporterType.Sprite;",
        "ti.spriteImportMode = SpriteImportMode.Single;",
    ]),
    "OnPostprocessSprites": ("OnPreprocessTexture", [
        "var ti = (TextureImporter)assetImporter;",
        "ti.textureType = TextureImporterType.Sprite;",
        "ti.spriteImportMode = SpriteImportMode.Single;",
    ]),
    "OnPostprocessCubemap": ("OnPreprocessTexture", [
        "var ti = (TextureImporter)assetImporter;",
        "ti.textureShape = TextureImporterShape.TextureCube;",
        "ti.generateCubemap = TextureImporterGenerateCubemap.Spheremap;",
    ]),
    "OnPostprocessMaterial": ("OnPreprocessModel", [
        "var mi = (ModelImporter)assetImporter;",
        "mi.materialImportMode = ModelImporterMaterialImportMode.ImportStandard;",
    ]),
    "OnPostprocessTexture2DArray": ("OnPreprocessTexture", [
        "var ti = (TextureImporter)assetImporter;",
        "var settings = new TextureImporterSettings();",
        "ti.ReadTextureSettings(settings);",
        "settings.textureShape = TextureImporterShape.Texture2DArray;",
        "settings.flipbookColumns = 2;",
        "settings.flipbookRows = 1;",
        "ti.SetTextureSettings(settings);",
    ]),
    "OnPostprocessTexture3D": ("OnPreprocessTexture", [
        "var ti = (TextureImporter)assetImporter;",
        "var settings = new TextureImporterSettings();",
        "ti.ReadTextureSettings(settings);",
        "settings.textureShape = TextureImporterShape.Texture3D;",
        "settings.flipbookColumns = 2;",
        "settings.flipbookRows = 1;",
        "ti.SetTextureSettings(settings);",
    ]),
}


def _params_str(params) -> str:
    return ", ".join(f"{ptype} {name}" for name, ptype in params)


def _probe_write(sentinel_path: str, probe_text: str = "Hello World") -> str:
    escaped = sentinel_path.replace("\\", "\\\\").replace('"', '\\"')
    escaped_probe = probe_text.replace('"', '\\"')
    return f'System.IO.File.WriteAllText(@"{escaped}", "{escaped_probe}");'


def render_asset_postprocessor(method_name: str, sentinel_path: str, class_name: str = "ProbePostprocessor", fixture_name: str = "") -> str:
    params, kind, _asset_kind = ASSET_POSTPROCESSOR_METHODS[method_name]
    static_kw = "static " if kind == "static_void" else ""
    if kind == "instance_return_material":
        return_type = "Material"
        return_stmt = "return null; // let Unity's default assignment stand"
    else:
        return_type = "void"
        return_stmt = ""

    lines = [
        "using UnityEngine;",
        "using UnityEditor;",
        "using UnityEditor.AssetImporters;",  # MaterialDescription lives here, not UnityEditor
        "",
        f"public class {class_name} : AssetPostprocessor",
        "{",
        f"\t{static_kw}{return_type} {method_name}({_params_str(params)})",
        "\t{",
        f"\t\t{_probe_write(sentinel_path)}",
    ]
    if return_stmt:
        lines.append(f"\t\t{return_stmt}")
    lines += ["\t}"]

    setup_entry = _SETUP_METHODS.get(method_name)
    if setup_entry:
        setup_method, setup_body = setup_entry
        lines += ["", f"\tvoid {setup_method}()", "\t{"]
        if fixture_name:
            lines += [f'\t\tif (!assetPath.EndsWith("{fixture_name}")) return;']
        lines += [f"\t\t{line}" for line in setup_body]
        lines += ["\t}"]

    lines += ["}", ""]
    return "\n".join(lines)


def render_scripted_importer(sentinel_path: str, extension: str, class_name: str = "ProbeScriptedImporter") -> str:
    return "\n".join([
        "using UnityEngine;",
        "using UnityEditor.AssetImporters;",
        "",
        f'[ScriptedImporter(1, "{extension}")]',
        f"public class {class_name} : ScriptedImporter",
        "{",
        "\tpublic override void OnImportAsset(AssetImportContext ctx)",
        "\t{",
        f"\t\t{_probe_write(sentinel_path)}",
        "\t\tvar go = new GameObject();",
        '\t\tctx.AddObjectToAsset("main", go);',
        "\t\tctx.SetMainObject(go);",
        "\t}",
        "}",
        "",
    ])


def render_build_interface(method_name: str, sentinel_path: str, class_name: str = "ProbeBuildCallback") -> str:
    entry = BUILD_INTERFACE_METHODS[method_name]
    interface = entry["interface"]
    params = entry["params"]
    return_type = entry["return_type"]
    if return_type == "void":
        return_stmt = ""
    else:
        return_stmt = "\t\treturn assemblies; // pass through unmodified"

    lines = [
        "using UnityEngine;",
        "using UnityEditor;",
        "using UnityEditor.Build;",
        "using UnityEditor.Build.Reporting;",
        "using UnityEngine.SceneManagement;",
        "",
        f"public class {class_name} : {interface}",
        "{",
        "\tpublic int callbackOrder => 0;",
        "",
        f"\tpublic {return_type} {method_name}({_params_str(params)})",
        "\t{",
        f"\t\t{_probe_write(sentinel_path)}",
    ]
    if return_stmt:
        lines.append(return_stmt)
    lines += ["\t}", "}", ""]
    return "\n".join(lines)
