"""
CLI: run Algorithm 3 (CallbackAnalysis) against the real local Godot editor for Godot's import
and/or export candidate set, and report the confirmed Overrides[].

Usage:
    python run_algorithm3.py --context import
    python run_algorithm3.py --context export
    python run_algorithm3.py --context all --json results.json
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from candidates import export_candidates, import_candidates
from probe_harness import callback_analysis


def run(context: str) -> list:
    candidates = import_candidates() if context == "import" else export_candidates()
    print(f"Callbacks[] for context={context}: {len(candidates)} candidates")
    results = []
    for index, candidate in enumerate(candidates, start=1):
        start = time.time()
        result = callback_analysis([candidate], context)[0]
        elapsed = time.time() - start
        status = "CONFIRMED" if result.probe_executed else "not invoked"
        flag = "" if result.error is None else f"  [warning: {result.error}]"
        print(f"  [{index}/{len(candidates)}] {candidate.signature}: {status} ({elapsed:.1f}s){flag}")
        results.append(result)
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--context", choices=["import", "export", "all"], default="all")
    parser.add_argument("--json", type=Path, help="write full results (incl. stdout tails) here")
    args = parser.parse_args()

    contexts = ["import", "export"] if args.context == "all" else [args.context]
    all_results = {}
    for context in contexts:
        all_results[context] = run(context)

    print()
    for context, results in all_results.items():
        confirmed = [r for r in results if r.probe_executed]
        print(f"=== {context}: {len(confirmed)}/{len(results)} confirmed as Overrides[] ===")
        not_confirmed = [r for r in results if not r.probe_executed]
        if not_confirmed:
            print("  NOT confirmed (engine did not invoke the probe):")
            for r in not_confirmed:
                print(f"    - {r.candidate.signature}" + (f" (error: {r.error})" if r.error else ""))

    if args.json:
        payload = {
            context: [
                {
                    "signature": r.candidate.signature,
                    "probe_executed": r.probe_executed,
                    "error": r.error,
                    "stdout_tail": r.stdout_tail,
                }
                for r in results
            ]
            for context, results in all_results.items()
        }
        args.json.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        print(f"\nwrote {args.json}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
