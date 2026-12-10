# Algorithm 3 — Custom Callback State Analysis (UE5)

Same methodology as [`IBM/algorithm3_godot/`](../algorithm3_godot) and
[`IBM/algorithm3_unity/`](../algorithm3_unity), applied to the real, locally installed
**Unreal Engine 5.6** (the exact major version the paper targets: "UE 5"). See those folders'
READMEs for the full Algorithm 3 pseudocode mapping.

```sh
cd IBM/algorithm3_ue5
python run_algorithm3.py --context build
python run_algorithm3.py --context import
python run_algorithm3.py --context all --json results/overrides.json
python capture_real_trace.py build
python capture_real_trace.py import
```

(Hardcodes `UE_ROOT = "/Users/Shared/Epic Games/UE_5.6"` in `probe_harness.py` — adjust if your
install differs. Needs Xcode for compilation. **Read the "Local engine config change" section
below before running** — it documents a change this development made to the engine install
outside this repo, not just inside it.)

`capture_real_trace.py` is the real-trace-capture counterpart used by `IBM/generate_sample_traces.py` to build `IBM/traces/ue5_*`: same compile/run mechanism, but logs the real ordered delegate/build-step firing sequence instead of probing one candidate at a time.

