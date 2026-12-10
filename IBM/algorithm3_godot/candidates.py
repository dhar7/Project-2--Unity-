"""
Callbacks[] -- the candidate input to Algorithm 3 -- sourced from IMPGuard/imps_catalog.py
(the repo's single hand-maintained catalog of the paper's Table 1 ground truth), not retyped
here, for the same reason IBM/phi_sources.py does this: one source of truth.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import List

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "IMPGuard"))
from imps_catalog import catalog as _imp_catalog  # noqa: E402

from probe_harness import Candidate, IMPORT_CLASSES, EXPORT_CLASSES
from signatures import CLASS_METHODS


def _split_signature(signature: str) -> tuple[str, str]:
    class_name, _, method = signature.rpartition(".")
    return class_name, method.rstrip("()")


def _validated(class_name: str, method: str, imp: str, allowed_classes: dict) -> bool:
    if class_name not in allowed_classes:
        return False
    if method not in CLASS_METHODS.get(class_name, {}):
        raise ValueError(
            f"catalog entry {imp!r} names method {method!r} not found on the real engine's "
            f"ClassDB-derived method table for {class_name!r} (see signatures.py)"
        )
    return True


def import_candidates() -> List[Candidate]:
    out = []
    for entry in _imp_catalog():
        if entry["engine"] != "godot" or entry["phase"] != "import":
            continue
        class_name, method = _split_signature(entry["imp"])
        if not _validated(class_name, method, entry["imp"], IMPORT_CLASSES):
            continue
        out.append(Candidate("godot", class_name, method))
    return out


def export_candidates() -> List[Candidate]:
    out = []
    for entry in _imp_catalog():
        if entry["engine"] != "godot" or entry["phase"] != "export":
            continue
        class_name, method = _split_signature(entry["imp"])
        if not _validated(class_name, method, entry["imp"], EXPORT_CLASSES):
            continue
        out.append(Candidate("godot", class_name, method))
    return out


def entry_symbol_candidate() -> Candidate:
    return Candidate("godot", "GDExtension", "entry_symbol")
