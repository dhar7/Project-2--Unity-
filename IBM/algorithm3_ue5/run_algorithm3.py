"""
CLI: run Algorithm 3 (CallbackAnalysis) against the real local UE5 editor for UE5's build
(UBT.PreBuildSteps/PostBuildSteps) and import (FEditorDelegates/UImportSubsystem) candidates.

Usage:
    python run_algorithm3.py --context build
    python run_algorithm3.py --context import
    python run_algorithm3.py --context all --json results/overrides.json
"""

from __future__ import annotations

import argparse
import json
import shutil
import tempfile
import time
from pathlib import Path

from probe_harness import (
    BUILD_STEP_CANDIDATES,
    trigger_pipeline_build_step,
    trigger_pipeline_import_delegates,
)


def run_build() -> list:
    results = []
    for step_name, signature in BUILD_STEP_CANDIDATES.items():
        project = Path(tempfile.mkdtemp(prefix="alg3_ue5_build_"))
        try:
            start = time.time()
            result = trigger_pipeline_build_step(step_name, project)
            elapsed = time.time() - start
            status = "CONFIRMED" if result.probe_executed else "not invoked"
            print(f"  {signature}: {status} ({elapsed:.1f}s)" + (f"  [error: {result.error}]" if result.error else ""))
            results.append(result)
        finally:
            shutil.rmtree(project, ignore_errors=True)
    return results


def run_import() -> list:
    project = Path(tempfile.mkdtemp(prefix="alg3_ue5_import_"))
    try:
        start = time.time()
        results_by_sig = trigger_pipeline_import_delegates(project)
        elapsed = time.time() - start
        results = list(results_by_sig.values())
        for r in results:
            status = "CONFIRMED" if r.probe_executed else "not invoked"
            print(f"  {r.signature}: {status}" + (f"  [error: {r.error}]" if r.error else ""))
        print(f"  (single compiled run covering all 4 candidates: {elapsed:.1f}s)")
        return results
    finally:
        shutil.rmtree(project, ignore_errors=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--context", choices=["import", "build", "all"], default="all")
    parser.add_argument("--json", type=Path, help="write full results (incl. stdout tails) here")
    args = parser.parse_args()

    contexts = ["import", "build"] if args.context == "all" else [args.context]
    all_results = {}
    for context in contexts:
        print(f"=== {context} ===")
        all_results[context] = run_build() if context == "build" else run_import()

    print()
    for context, results in all_results.items():
        confirmed = [r for r in results if r.probe_executed]
        print(f"=== {context}: {len(confirmed)}/{len(results)} confirmed as Overrides[] ===")

    if args.json:
        payload = {
            context: [
                {"signature": r.signature, "probe_executed": r.probe_executed, "error": r.error, "stdout_tail": r.stdout_tail}
                for r in results
            ]
            for context, results in all_results.items()
        }
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        print(f"\nwrote {args.json}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
