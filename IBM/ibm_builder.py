"""
Import-Build Pipeline Model (IBM) construction.

Implements the paper's Section 5.2 ("RT3DE Import-Build Pipeline Model" / "IBM Derivation")
exactly as formalized there:

    For engine e and execution context k in {IMPORT, BUILD}, let T_{e,k} = {tau_1, ..., tau_n}
    be execution traces collected across runs over diverse asset inputs and pipeline
    invocations, where each trace tau = <f_1, ..., f_m> records the callback signatures
    returned by Algorithm 1 or Algorithm 2 in execution order.

    The state abstraction function phi_k : f -> S maps each observed callback signature to
    the abstract state S in P_k corresponding to the trace region in which f consistently
    appears.

    Applying phi_k to a trace tau = <f_1, ..., f_m> yields the state sequence
    pi_tau = <phi_k(f_1), ..., phi_k(f_m)>, and merging consecutive repetitions yields a
    canonical state path pi_hat_tau.

    The IBM for engine e under context k is the finite state machine
    M_{e,k} = (Q_{e,k}, delta_{e,k}, q0), where:
      Q_{e,k}     = { S | exists tau in T_{e,k} such that S in pi_hat_tau }
      delta_{e,k} subset Q_{e,k} x Q_{e,k}, where (S_i, S_j) in delta_{e,k} iff there exists
                  some tau in T_{e,k} such that S_j immediately follows S_i in pi_hat_tau
      q0          = the initial state corresponding to the first state in the canonical state
                  paths for context k, i.e. the entry point of the import or build workflow

This module implements exactly that construction and nothing else: it is engine-agnostic and
contains no hardcoded callback name, class name, or per-engine assumption anywhere in it. The
two inputs it takes -- the traces T_{e,k} and the state-abstraction function phi_k -- are
supplied by the caller (see phi_sources.py and traces/ in this same folder for how Unity, UE5,
and Godot are instantiated against this generic builder).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

Trace = Sequence[str]
StatePath = Tuple[str, ...]


def canonicalize(trace: Trace, phi: Dict[str, str]) -> StatePath:
    """pi_hat_tau: map a raw callback-signature trace through phi, then merge consecutive
    repetitions of the same state.

    phi is a partial function: a callback signature with no entry in phi carries no claim
    about which pipeline stage it belongs to and is skipped, rather than guessed at.
    """
    path: List[str] = []
    for signature in trace:
        state = phi.get(signature)
        if state is None:
            continue
        if not path or path[-1] != state:
            path.append(state)
    return tuple(path)


@dataclass
class IBM:
    """The finite state machine M_{e,k} = (Q, delta, q0) for one (engine, context) pair."""

    states: Set[str] = field(default_factory=set)
    transitions: Set[Tuple[str, str]] = field(default_factory=set)
    initial_state: Optional[str] = None
    canonical_paths: List[StatePath] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "states": sorted(self.states),
            "transitions": sorted(self.transitions),
            "initial_state": self.initial_state,
            "canonical_paths": [list(p) for p in self.canonical_paths],
        }

    def to_dot(self, name: str = "IBM") -> str:
        safe_name = "".join(ch if ch.isalnum() else "_" for ch in name) or "IBM"
        lines = [f"digraph {safe_name} {{", '    rankdir="LR";', '    node [shape=circle];']
        for state in sorted(self.states):
            shape = "doublecircle" if state == self.initial_state else "circle"
            lines.append(f'    "{state}" [shape={shape}];')
        for src, dst in sorted(self.transitions):
            lines.append(f'    "{src}" -> "{dst}";')
        lines.append("}")
        return "\n".join(lines)


def build_ibm(traces: Iterable[Trace], phi: Dict[str, str]) -> IBM:
    """Construct M_{e,k} = (Q, delta, q0) from a set of execution traces and a state
    abstraction function, exactly per the IBM Derivation in Section 5.2.

    Traces that disagree on the first state of their canonical path are a modeling error
    (the paper defines a single q0 per engine/context -- "the entry point of the import or
    build workflow" -- not one per trace) and are reported rather than silently resolved by
    picking whichever trace happened to be processed first.
    """
    canonical_paths: List[StatePath] = []
    states: Set[str] = set()
    transitions: Set[Tuple[str, str]] = set()
    first_states: Set[str] = set()

    for trace in traces:
        path = canonicalize(trace, phi)
        if not path:
            continue
        canonical_paths.append(path)
        states.update(path)
        first_states.add(path[0])
        for i in range(len(path) - 1):
            transitions.add((path[i], path[i + 1]))

    if len(first_states) > 1:
        raise ValueError(
            "Traces disagree on the pipeline's entry point (q0): "
            f"observed first states = {sorted(first_states)}. The paper defines a single q0 "
            "per engine/context; reconcile phi or the input traces instead of picking one."
        )

    initial_state = next(iter(first_states), None)
    return IBM(
        states=states,
        transitions=transitions,
        initial_state=initial_state,
        canonical_paths=canonical_paths,
    )


def load_phi(path: Path) -> Dict[str, str]:
    return json.loads(path.read_text(encoding="utf-8"))


def load_traces(directory: Path) -> List[Trace]:
    """Load every *.json trace file in a directory. Each file is either a bare JSON list of
    signature strings, or {"trace": [...], ...other metadata the caller may want to keep}."""
    traces: List[Trace] = []
    for file in sorted(directory.glob("*.json")):
        data = json.loads(file.read_text(encoding="utf-8"))
        if isinstance(data, dict) and "trace" in data:
            traces.append(list(data["trace"]))
        elif isinstance(data, list):
            traces.append(list(data))
        else:
            raise ValueError(
                f"{file}: expected a JSON list of signatures or an object with a 'trace' key"
            )
    return traces
