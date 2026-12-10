"""
Callbacks[] for Unity, sourced from IMPGuard/imps_catalog.py (the repo's single hand-maintained
catalog of the paper's Table 6 ground truth), not retyped here -- same reasoning as
IBM/phi_sources.py and IBM/algorithm3_godot/candidates.py.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import List

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "IMPGuard"))
from imps_catalog import catalog as _imp_catalog  # noqa: E402

from probe_harness import Candidate
from signatures import ASSET_POSTPROCESSOR_METHODS, BUILD_INTERFACE_METHODS

_SCRIPTED_IMPORTER_METHODS = {"OnImportAsset"}


def _split_signature(signature: str) -> tuple[str, str]:
    class_name, _, method = signature.rpartition(".")
    return class_name, method.rstrip("()")


def import_candidates() -> List[Candidate]:
    out = []
    for entry in _imp_catalog():
        if entry["engine"] != "unity" or entry["phase"] != "import":
            continue
        class_name, method = _split_signature(entry["imp"])
        if class_name == "AssetPostprocessor":
            if method not in ASSET_POSTPROCESSOR_METHODS:
                raise ValueError(
                    f"catalog entry {entry['imp']!r} names method {method!r} not found in "
                    f"signatures.ASSET_POSTPROCESSOR_METHODS (the real, compiler-verified Unity signature table)"
                )
        elif class_name == "ScriptedImporter":
            if method not in _SCRIPTED_IMPORTER_METHODS:
                raise ValueError(f"catalog entry {entry['imp']!r} names an unrecognized ScriptedImporter method {method!r}")
        else:
            continue
        out.append(Candidate("unity", class_name, method, "import"))
    return out


def build_candidates() -> List[Candidate]:
    out = []
    for entry in _imp_catalog():
        if entry["engine"] != "unity" or entry["phase"] != "build":
            continue
        _class_name, method = _split_signature(entry["imp"])
        if method not in BUILD_INTERFACE_METHODS:
            raise ValueError(
                f"catalog entry {entry['imp']!r} names method {method!r} not found in "
                f"signatures.BUILD_INTERFACE_METHODS (the real, compiler-verified Unity signature table)"
            )
        out.append(Candidate("unity", "BuildPipeline", method, "build"))
    return out
