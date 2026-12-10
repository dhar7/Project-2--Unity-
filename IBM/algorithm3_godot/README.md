# Algorithm 3 — Custom Callback State Analysis (Godot)

This implements the paper's Algorithm 3 **literally**, against the real, locally installed
Godot editor (`v4.7.2.stable.official.ed1daf0bf`) — not a simulation, approximation, or static
heuristic. Per the paper:

```
function CallbackAnalysis(Callbacks[], Context)
    Overrides <- []
    for each callback f in Callbacks do
        f' <- Override(f, Probe("Hello World")); tau <- TriggerPipeline(Context)
        if ProbeExecuted(f', tau): Overrides.add(f)
    end for
    return Overrides
end function
```

| Algorithm 3 | This implementation |
|---|---|
| `Callbacks[]` | [`candidates.py`](candidates.py) |
| `f' <- Override(f, Probe(...))` | [`gdscript_codegen.render_class`](gdscript_codegen.py) — every method of the candidate's class gets a safe stub from [`signatures.py`](signatures.py) *except* the one under test, which writes `"Hello World"` to a sentinel file |
| `tau <- TriggerPipeline(Context)` | [`probe_harness.py`](probe_harness.py)'s `_run_godot` — a real `godot --headless --editor ...` subprocess against a freshly generated, self-contained test project |
| `ProbeExecuted(f', tau)` | whether the sentinel file actually exists afterward |
| `Overrides[]` | [`run_algorithm3.py`](run_algorithm3.py) collects every candidate whose probe executed |

Run it yourself:

```sh
cd IBM/algorithm3_godot
python run_algorithm3.py --context import
python run_algorithm3.py --context export
python run_algorithm3.py --context all --json results/overrides.json
python capture_real_trace.py import both
python capture_real_trace.py export
```

(Needs the `godot` binary on `PATH` — tested against v4.7.2. No other dependency.)

`capture_real_trace.py` is the real-trace-capture counterpart used by `IBM/generate_sample_traces.py` to build `IBM/traces/godot_*`: same mechanism, but logs every method's real invocation instead of probing one candidate at a time.

