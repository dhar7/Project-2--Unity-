from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from phi_sources import (
    S_ARTIFACT,
    S_POSTBUILD,
    _BUILD_IMP_STATE,
    _FIGURE2A_EDGE_LABELS,
    _FIGURE2B_EDGE_LABELS,
    _GODOT_BUILD_MARKERS,
    _GODOT_IMPORT_MARKERS,
    _SERIALIZE_ENTRY_MARKER,
)

HERE = Path(__file__).resolve().parent
TRACES = HERE / "traces"

sys.path.insert(0, str(HERE.parent / "IMPGuard"))
from imps_catalog import catalog as imp_catalog

UNITY_REFRESH, UE5_REFRESH, _ = _FIGURE2A_EDGE_LABELS[0]
UNITY_GET_IMPORTER, UE5_FACTORY_CAN_IMPORT, _ = _FIGURE2A_EDGE_LABELS[1]
UNITY_SERIALIZE_MARKER = _SERIALIZE_ENTRY_MARKER["unity"]
UE5_SERIALIZE_MARKER = _SERIALIZE_ENTRY_MARKER["ue5"]
UNITY_SAVE_ASSETS, UE5_SAVE_PACKAGE, _ = _FIGURE2A_EDGE_LABELS[4]

UNITY_BUILD_PLAYER, UE5_UBT_BUILD, _ = _FIGURE2B_EDGE_LABELS[0]
_COMPILATION_SUCCESS = _FIGURE2B_EDGE_LABELS[1][0]
_SUCCESS = _FIGURE2B_EDGE_LABELS[2][0]

GODOT_PARSE_MARKER = next(k for k, v in _GODOT_IMPORT_MARKERS.items() if v == "S_Parse")
GODOT_CONVERT_MARKER = next(k for k, v in _GODOT_IMPORT_MARKERS.items() if v == "S_Convert")
GODOT_SERIALIZE_MARKER = next(k for k, v in _GODOT_IMPORT_MARKERS.items() if v == "S_Serialize")
GODOT_READY_MARKER = next(k for k, v in _GODOT_IMPORT_MARKERS.items() if v == "S_Ready")
GODOT_COMPILE_MARKER = next(k for k, v in _GODOT_BUILD_MARKERS.items() if v == "S_Compile")
GODOT_ARTIFACT_MARKER = next(k for k, v in _GODOT_BUILD_MARKERS.items() if v == "S_Artifact")

_CANONICAL_IMPS_BY_BARE_NAME = {}
for _entry in imp_catalog():
    _canonical = _entry["imp"]
    _bare = _canonical[:-2] if _canonical.endswith("()") else _canonical
    _CANONICAL_IMPS_BY_BARE_NAME[_bare] = _canonical
    _CANONICAL_IMPS_BY_BARE_NAME[_canonical] = _canonical


def _normalize(signature: str) -> str:
    return _CANONICAL_IMPS_BY_BARE_NAME.get(signature, signature)


def _run_capture(cwd: Path, args: list[str]) -> list[str]:
    completed = subprocess.run(
        [sys.executable, "capture_real_trace.py", *args],
        cwd=str(cwd), capture_output=True, text=True, timeout=1800,
    )
    if completed.returncode != 0:
        raise RuntimeError(f"{cwd.name} capture_real_trace.py {' '.join(args)} failed:\n{completed.stderr}")
    return [_normalize(s) for s in json.loads(completed.stdout)]


def _insert_at_state_boundary(real_sequence: list[str], classify, boundary_state: str, markers: list[str]) -> list[str]:
    boundary = len(real_sequence)
    for index, signature in enumerate(real_sequence):
        if classify(signature) == boundary_state:
            boundary = index
            break
    return real_sequence[:boundary] + markers + real_sequence[boundary:]


def build_unity_import(real_sequence: list[str]) -> list[str]:
    return [UNITY_REFRESH, UNITY_GET_IMPORTER] + real_sequence + [UNITY_SERIALIZE_MARKER, UNITY_SAVE_ASSETS]


def build_ue5_import(real_sequence: list[str]) -> list[str]:
    return [UE5_REFRESH, UE5_FACTORY_CAN_IMPORT] + real_sequence + [UE5_SERIALIZE_MARKER, UE5_SAVE_PACKAGE]


def build_godot_import(real_sequence: list[str]) -> list[str]:
    return [GODOT_PARSE_MARKER, GODOT_CONVERT_MARKER] + real_sequence + [GODOT_SERIALIZE_MARKER, GODOT_READY_MARKER]


def build_unity_or_ue5_build(real_sequence: list[str], build_marker: str) -> list[str]:
    with_build_markers = _insert_at_state_boundary(
        real_sequence, lambda s: _BUILD_IMP_STATE.get(s), S_POSTBUILD, [build_marker, _COMPILATION_SUCCESS]
    )
    return with_build_markers + [_SUCCESS]


def build_godot_export(real_sequence: list[str]) -> list[str]:
    return [GODOT_COMPILE_MARKER] + real_sequence + [GODOT_ARTIFACT_MARKER]


def main() -> None:
    godot_dir = HERE / "algorithm3_godot"
    unity_dir = HERE / "algorithm3_unity"
    ue5_dir = HERE / "algorithm3_ue5"

    traces_by_path: dict[str, list[list[str]]] = {}

    traces_by_path["unity_import"] = [
        build_unity_import(_run_capture(unity_dir, ["import", "rich"])),
        build_unity_import(_run_capture(unity_dir, ["import", "texture"])),
    ]
    traces_by_path["unity_build"] = [
        build_unity_or_ue5_build(_run_capture(unity_dir, ["build"]), UNITY_BUILD_PLAYER),
    ]

    traces_by_path["godot_import"] = [
        build_godot_import(_run_capture(godot_dir, ["import", "both"])),
        build_godot_import(_run_capture(godot_dir, ["import", "asset"])),
    ]
    traces_by_path["godot_build"] = [
        build_godot_export(_run_capture(godot_dir, ["export"])),
    ]

    traces_by_path["ue5_import"] = [
        build_ue5_import(_run_capture(ue5_dir, ["import"])),
    ]
    traces_by_path["ue5_build"] = [
        build_unity_or_ue5_build(_run_capture(ue5_dir, ["build"]), UE5_UBT_BUILD),
    ]

    for subdir, traces in traces_by_path.items():
        out_dir = TRACES / subdir
        out_dir.mkdir(parents=True, exist_ok=True)
        for existing in out_dir.glob("*.json"):
            existing.unlink()
        for index, trace in enumerate(traces, start=1):
            out_path = out_dir / f"trace_{index}.json"
            out_path.write_text(json.dumps(trace, indent=2) + "\n", encoding="utf-8")
            print(f"wrote {out_path.relative_to(HERE)} ({len(trace)} signatures)")


if __name__ == "__main__":
    main()
