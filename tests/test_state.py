"""Tests for the state boundary: every change is recorded, atomic, and provable."""

import pytest

from harness.state import StateStore, state_hash
from harness.trace import read_trace


def _events(trace, kind):
    return [e for e in read_trace(trace.path) if e["type"] == kind]


def test_hash_is_stable_and_order_independent():
    assert state_hash({"a": 1, "b": 2}) == state_hash({"b": 2, "a": 1})
    assert state_hash({"a": 1}) != state_hash({"a": 2})


def test_mutate_records_intent_then_commit_with_hashes(tmp_path, trace):
    store = StateStore(tmp_path / "s.json", trace, initial={"n": 0})
    before = state_hash(store.read())
    store.mutate("increment", lambda s: {**s, "n": s["n"] + 1})

    assert store.read() == {"n": 1}
    types = [e["type"] for e in read_trace(trace.path)]
    assert types == ["state_intent", "state_committed"]
    committed = _events(trace, "state_committed")[0]["data"]
    assert committed["hash_before"] == before
    assert committed["hash_after"] == state_hash({"n": 1})


def test_failed_write_leaves_state_unchanged_and_is_recorded(tmp_path, trace):
    store = StateStore(tmp_path / "s.json", trace, initial={"n": 0})
    store.fail_next_write = True
    with pytest.raises(OSError):
        store.mutate("increment", lambda s: {**s, "n": s["n"] + 1})

    assert store.read() == {"n": 0}
    failed = _events(trace, "state_failed")[0]["data"]
    assert failed["hash_unchanged"] == state_hash({"n": 0})
    assert _events(trace, "state_committed") == []


def test_change_function_cannot_alter_the_original(tmp_path, trace):
    store = StateStore(tmp_path / "s.json", trace, initial={"items": []})

    def bad_change(state):
        state["items"].append("x")
        raise ValueError("changed my mind")

    with pytest.raises(ValueError):
        store.mutate("append", bad_change)
    assert store.read() == {"items": []}
