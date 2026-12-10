# IBM — RT3DE Import-Build Pipeline Model

Implements the paper's Section 5.2 ("RT3DE Import-Build Pipeline Model" / "IBM Derivation")
and Figure 2 ("Formalization of Import/Build Pipelines in RT3DEs") for Unity, UE5, and Godot.



## Running it

```sh
cd IBM
python generate_sample_traces.py     # (re)writes traces/*/*.json from phi_sources.py's tokens
python build_ibm.py                  # prints Q, delta, q0, and canonical paths for all 6 pairs
python -m pytest tests/              # engine-agnostic correctness tests for ibm_builder.py
```

No external dependencies beyond the standard library for `ibm_builder.py`/`phi_sources.py`/
`build_ibm.py`; `pytest` is only needed to run the tests (already installed into
`IMPGuard/.venv` in this repo; reuse that venv or `pip install pytest` in your own).
