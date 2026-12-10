"""
CLI: construct and print the IBM (Import-Build Pipeline Model, paper Section 5.2) for one or
all (engine, context) pairs, from the traces/ directory and phi_sources.py.

Usage:
    python build_ibm.py                              # all six (engine, context) pairs
    python build_ibm.py --engine unity --context import
    python build_ibm.py --engine godot --context build --dot out.dot
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ibm_builder import build_ibm, load_traces
from phi_sources import build_phi

HERE = Path(__file__).resolve().parent
ENGINES = ("unity", "ue5", "godot")
CONTEXTS = ("import", "build")


def run_one(engine: str, context: str, dot_out: Path | None, json_out: Path | None) -> None:
    trace_dir = HERE / "traces" / f"{engine}_{context}"
    if not trace_dir.is_dir():
        print(f"[{engine}/{context}] no traces directory at {trace_dir}", file=sys.stderr)
        return

    traces = load_traces(trace_dir)
    if not traces:
        print(f"[{engine}/{context}] no trace files found in {trace_dir}", file=sys.stderr)
        return

    phi = build_phi(engine, context)

    try:
        ibm = build_ibm(traces, phi)
    except ValueError as error:
        print(f"[{engine}/{context}] FAILED: {error}", file=sys.stderr)
        return

    print(f"=== {engine} / {context} ===")
    print(f"  traces loaded : {len(traces)} (from {trace_dir.relative_to(HERE)})")
    print(f"  q0            : {ibm.initial_state}")
    print(f"  Q  ({len(ibm.states)})       : {sorted(ibm.states)}")
    print(f"  delta ({len(ibm.transitions)}):")
    for src, dst in sorted(ibm.transitions):
        marker = "  (loop-back)" if dst in {p[0] for p in ibm.canonical_paths} and dst != src and _is_backward(ibm, src, dst) else ""
        print(f"      {src} -> {dst}{marker}")
    for index, path in enumerate(ibm.canonical_paths, start=1):
        print(f"  canonical path #{index}: {' -> '.join(path)}")
    print()

    if dot_out is not None:
        dot_out.write_text(ibm.to_dot(f"{engine}_{context}"), encoding="utf-8")
        print(f"  wrote DOT to {dot_out}")
    if json_out is not None:
        json_out.write_text(json.dumps(ibm.to_dict(), indent=2), encoding="utf-8")
        print(f"  wrote JSON to {json_out}")


def _is_backward(ibm, src: str, dst: str) -> bool:
    """Best-effort heuristic purely for CLI display: flag a transition as a loop-back if dst
    appears earlier than src in at least one canonical path (used only to annotate output, not
    part of the IBM construction itself)."""
    for path in ibm.canonical_paths:
        if src in path and dst in path:
            if path.index(dst) < path.index(src):
                return True
    return False


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", choices=ENGINES, help="restrict to one engine")
    parser.add_argument("--context", choices=CONTEXTS, help="restrict to one context")
    parser.add_argument("--dot", type=Path, help="write Graphviz DOT for the selected (engine, context) pair here (requires both --engine and --context)")
    parser.add_argument("--json", type=Path, help="write the FSM as JSON here (requires both --engine and --context)")
    args = parser.parse_args()

    if (args.dot or args.json) and not (args.engine and args.context):
        parser.error("--dot/--json require both --engine and --context")

    engines = [args.engine] if args.engine else ENGINES
    contexts = [args.context] if args.context else CONTEXTS

    for engine in engines:
        for context in contexts:
            run_one(engine, context, args.dot, args.json)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
