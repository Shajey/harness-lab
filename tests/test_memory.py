"""Tests for temporal memory: 'what is true at time T', not 'what was written last'."""

from datetime import timedelta

import pytest

from harness.memory import Memory, memory_tools
from harness.trace import read_trace

MOVE_DAY = "2026-12-15T00:00:00-05:00"


@pytest.fixture
def memory(tmp_path, trace, clock):
    return Memory(tmp_path / "memory.json", trace, clock)


def test_fact_defaults_to_now_and_records_the_clock_time(memory, start):
    fact = memory.remember("home_city", "London", None, "session 1")
    assert fact.valid_from == start.isoformat()
    assert fact.recorded_at == start.isoformat()
    assert memory.value_at("home_city", start).value == "London"


def test_planned_move_is_not_true_until_its_date(memory, clock):
    memory.remember("home_city", "London", None, "session 1")
    memory.remember("home_city", "New York", MOVE_DAY, "session 2")

    assert memory.value_at("home_city", clock.now()).value == "London"
    assert [f.value for f in memory.upcoming_facts(clock.now())] == ["New York"]

    clock.advance(days=20)
    assert memory.value_at("home_city", clock.now()).value == "New York"
    assert memory.upcoming_facts(clock.now()) == []


def test_old_facts_are_kept_not_overwritten(memory):
    memory.remember("home_city", "London", None, "session 1")
    memory.remember("home_city", "New York", MOVE_DAY, "session 2")
    assert [f.value for f in memory.history("home_city")] == ["London", "New York"]


def test_correction_with_same_start_wins(memory, start):
    memory.remember("dog_name", "Biscuit", None, "session 1")
    memory.remember("dog_name", "Biscuits", None, "typo")
    memory.remember("dog_name", "Biscuit", None, "user corrected it")
    assert memory.value_at("dog_name", start).source == "user corrected it"


def test_unknown_before_first_fact(memory, start):
    memory.remember("partner", "Priya", None, "session 1")
    assert memory.value_at("partner", start - timedelta(days=1)) is None


def test_valid_from_needs_a_timezone(memory):
    with pytest.raises(ValueError, match="timezone"):
        memory.remember("home_city", "New York", "2026-12-15T00:00:00", "x")


def test_every_write_goes_through_the_state_boundary(memory, trace):
    memory.remember("home_city", "London", None, "session 1")
    types = [e["type"] for e in read_trace(trace.path)]
    assert types == ["state_intent", "state_committed"]


def test_tools_remember_and_recall(memory):
    remember, recall = memory_tools(memory)
    remember.run({"key": "home_city", "value": "London"})
    remember.run({"key": "home_city", "value": "New York", "valid_from": MOVE_DAY})
    text = recall.run({"key": "home_city"})
    assert text.index("London") < text.index("New York")
    assert "Nothing remembered" in recall.run({"key": "favourite_colour"})
