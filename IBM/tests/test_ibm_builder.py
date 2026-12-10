"""
Unit tests for ibm_builder.py using entirely synthetic states/signatures (S1, S2, ... / a, b,
...) -- deliberately not Unity/UE5/Godot names. The point of these tests is to prove the IBM
construction algorithm (canonicalize + build_ibm) is correct on its own terms, independent of
any engine: nothing here depends on, or should depend on, which engine the caller eventually
instantiates it for.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ibm_builder import build_ibm, canonicalize  # noqa: E402


def test_canonicalize_merges_consecutive_repeats():
    phi = {"a": "S1", "b": "S1", "c": "S1"}
    assert canonicalize(["a", "b", "c"], phi) == ("S1",)


def test_canonicalize_keeps_non_consecutive_repeats():
    # S1 reappears after S2 (e.g. a loop-back edge): both occurrences must survive.
    phi = {"a": "S1", "b": "S2", "c": "S1"}
    assert canonicalize(["a", "b", "c"], phi) == ("S1", "S2", "S1")


def test_canonicalize_skips_unmapped_signatures():
    phi = {"a": "S1", "c": "S2"}
    assert canonicalize(["a", "unknown", "c"], phi) == ("S1", "S2")


def test_canonicalize_empty_trace_or_all_unmapped():
    phi = {"a": "S1"}
    assert canonicalize([], phi) == ()
    assert canonicalize(["x", "y"], phi) == ()


def test_build_ibm_simple_linear_path():
    phi = {"a": "S1", "b": "S1", "c": "S2", "d": "S3"}
    ibm = build_ibm([["a", "b", "c", "d"]], phi)
    assert ibm.states == {"S1", "S2", "S3"}
    assert ibm.transitions == {("S1", "S2"), ("S2", "S3")}
    assert ibm.initial_state == "S1"
    assert ibm.canonical_paths == [("S1", "S2", "S3")]


def test_build_ibm_unions_states_and_transitions_across_traces():
    phi = {"a": "S1", "b": "S2", "c": "S3", "x": "S2", "y": "S4"}
    t1 = ["a", "b", "c"]
    t2 = ["a", "x", "y"]
    ibm = build_ibm([t1, t2], phi)
    assert ibm.states == {"S1", "S2", "S3", "S4"}
    assert ibm.transitions == {("S1", "S2"), ("S2", "S3"), ("S2", "S4")}
    assert ibm.initial_state == "S1"
    assert len(ibm.canonical_paths) == 2


def test_build_ibm_captures_loop_back_transition():
    # Mirrors Figure 2a's S_Callback -> S_Parse loop-back (SetDirty()/ForceSerialize()):
    # a trace can revisit an earlier state.
    phi = {"parse": "S_Parse", "convert": "S_Convert", "cb": "S_Callback", "loop": "S_Parse"}
    trace = ["parse", "convert", "cb", "loop", "convert", "cb"]
    ibm = build_ibm([trace], phi)
    assert ibm.transitions == {
        ("S_Parse", "S_Convert"),
        ("S_Convert", "S_Callback"),
        ("S_Callback", "S_Parse"),
    }
    assert ibm.canonical_paths == [
        ("S_Parse", "S_Convert", "S_Callback", "S_Parse", "S_Convert", "S_Callback")
    ]


def test_build_ibm_ignores_traces_with_no_mapped_signatures():
    phi = {"a": "S1"}
    ibm = build_ibm([["a"], ["unmapped_only"]], phi)
    assert len(ibm.canonical_paths) == 1


def test_build_ibm_raises_on_disagreeing_entry_point():
    phi = {"a": "S1", "b": "S2", "z": "S2"}
    t1 = ["a", "b"]
    t2 = ["z"]  # canonical path starts directly in S2, disagreeing with t1's S1 start
    with pytest.raises(ValueError, match="entry point"):
        build_ibm([t1, t2], phi)


def test_build_ibm_empty_input():
    ibm = build_ibm([], {"a": "S1"})
    assert ibm.states == set()
    assert ibm.transitions == set()
    assert ibm.initial_state is None
    assert ibm.canonical_paths == []


def test_to_dot_marks_initial_state_as_doublecircle():
    phi = {"a": "S1", "b": "S2"}
    ibm = build_ibm([["a", "b"]], phi)
    dot = ibm.to_dot("Test")
    assert '"S1" [shape=doublecircle];' in dot
    assert '"S2" [shape=circle];' in dot
    assert '"S1" -> "S2";' in dot
