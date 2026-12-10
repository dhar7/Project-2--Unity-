# Algorithm 3 — Custom Callback State Analysis (Unity)

Same methodology as [`IBM/algorithm3_godot/`](../algorithm3_godot), applied to the real, locally
installed Unity Editor (`6000.0.32f1` — the exact version the paper itself targets). See that
folder's README for the full Algorithm 3 pseudocode mapping; the short version:

| Algorithm 3 | This implementation |
|---|---|
| `Callbacks[]` | [`candidates.py`](candidates.py) — Unity's 25 import + 4 build candidates, read from `IMPGuard/imps_catalog.py` |
| `f' <- Override(f, Probe(...))` | [`csharp_codegen.py`](csharp_codegen.py) — a minimal C# class containing just the one candidate method |
| `tau <- TriggerPipeline(Context)` | [`probe_harness.py`](probe_harness.py) — a real `Unity -batchmode -nographics -quit ...` subprocess against a freshly generated project |
| `ProbeExecuted(f', tau)` | whether the sentinel file was written |

```sh
cd IBM/algorithm3_unity
python run_algorithm3.py --context import
python run_algorithm3.py --context build
python run_algorithm3.py --context all --json results/overrides.json
python capture_real_trace.py import rich
python capture_real_trace.py build
```

(Needs the Unity Editor installed at the path hardcoded in `probe_harness.py`'s `UNITY_BIN` —
adjust if your install differs. Tested against 6000.0.32f1.)

`capture_real_trace.py` is the real-trace-capture counterpart used by `IBM/generate_sample_traces.py` to build `IBM/traces/unity_*`: runs `Program Analysis/alg1unity.cs` for real and logs its actual captured callback sequence instead of probing one candidate at a time.

