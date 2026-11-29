"""Tests for the context compiler and its manifest."""

import pytest

from harness.context import FULL, HISTORY_ONLY, ContextCompiler, ContextPolicy
from harness.memory import Memory
from harness.providers.base import Message, Text, ToolCall, ToolResult


@pytest.fixture
def memory(tmp_path, trace, clock):
    return Memory(tmp_path / "memory.json", trace, clock)


def _turn(n, with_tool=False):
    """One user turn: a question, optionally a tool round trip, and an answer."""
    messages = [Message("user", [Text(f"question {n}")])]
    if with_tool:
        messages.append(Message("assistant", [ToolCall(f"c{n}", "get_current_time", {})]))
        messages.append(Message("user", [ToolResult(f"c{n}", "now")]))
    messages.append(Message("assistant", [Text(f"answer {n}")]))
    return messages


def test_time_is_always_in_the_system_prompt(clock, start):
    request, manifest = ContextCompiler(HISTORY_ONLY, clock).compile("BASE", _turn(1), [])
    assert request.system.startswith("BASE")
    assert start.isoformat() in request.system
    assert [s["name"] for s in manifest.sections] == ["base", "time"]


def test_memory_off_means_no_facts_even_if_memory_exists(clock, memory):
    memory.remember("home_city", "London", None, "s1")
    request, manifest = ContextCompiler(HISTORY_ONLY, clock, memory).compile("B", _turn(1), [])
    assert "London" not in request.system
    assert manifest.facts_now == []


def test_memory_on_shows_current_and_upcoming_separately(clock, memory):
    memory.remember("home_city", "London", None, "s1")
    memory.remember("home_city", "New York", "2026-12-15T00:00:00-05:00", "s2")
    request, manifest = ContextCompiler(FULL, clock, memory).compile("B", _turn(1), [])

    now_part, upcoming_part = request.system.split("## Planned changes")
    assert "London" in now_part and "New York" not in now_part
    assert "New York" in upcoming_part
    assert manifest.facts_now == ["home_city"]
    assert manifest.facts_upcoming == ["home_city"]


def test_window_keeps_last_turns_and_reports_what_was_dropped(clock, memory):
    messages = _turn(1) + _turn(2, with_tool=True) + _turn(3)
    policy = ContextPolicy("test", include_memory=False, history_turns=2)
    request, manifest = ContextCompiler(policy, clock).compile("B", messages, [])

    assert request.messages[0].content[0].text == "question 2"
    assert manifest.turns_total == 3
    assert manifest.turns_included == 2
    assert manifest.messages_dropped == 2


def test_window_never_splits_a_tool_call_from_its_result(clock):
    messages = _turn(1, with_tool=True) + _turn(2, with_tool=True)
    policy = ContextPolicy("test", include_memory=False, history_turns=1)
    request, _ = ContextCompiler(policy, clock).compile("B", messages, [])
    kinds = [type(b).__name__ for m in request.messages for b in m.content]
    assert kinds == ["Text", "ToolCall", "ToolResult", "Text"]


def test_compiler_does_not_change_the_conversation(clock):
    messages = _turn(1) + _turn(2)
    policy = ContextPolicy("test", include_memory=False, history_turns=1)
    ContextCompiler(policy, clock).compile("B", messages, [])
    assert len(messages) == 4


def test_memory_policy_without_memory_is_a_setup_error(clock):
    with pytest.raises(ValueError, match="needs a Memory"):
        ContextCompiler(FULL, clock)
