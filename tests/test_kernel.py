"""Tests for the kernel loop, using the fake provider. No paid calls."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from harness.clock import FixedClock
from harness.kernel import Conversation, run_turn
from harness.providers.base import ToolResult
from harness.providers.fake import FakeProvider, ScriptExhausted, call_tool, say
from harness.tools import current_time_tool
from harness.trace import Trace, read_trace

START = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)


@pytest.fixture
def clock():
    return FixedClock(START)


@pytest.fixture
def trace(clock, tmp_path: Path):
    return Trace(clock, runs_dir=tmp_path, run_id="test")


def test_plain_reply_ends_turn_in_one_step(clock, trace):
    provider = FakeProvider([say("Hello!")])
    result = run_turn(Conversation(), "Hi", provider, [], trace, system="sys")
    assert result.text == "Hello!"
    assert result.steps == 1
    assert result.reason == "end_turn"


def test_tool_call_is_run_and_result_sent_back(clock, trace):
    provider = FakeProvider(
        [call_tool("get_current_time", {}), say("It is 9 o'clock.")]
    )
    conversation = Conversation()
    result = run_turn(
        conversation, "What time is it?", provider, [current_time_tool(clock)], trace, "sys"
    )

    assert result.text == "It is 9 o'clock."
    assert result.steps == 2
    # The second model call must have seen the tool result containing the fixed time.
    second_request = provider.requests[1]
    tool_result = second_request.messages[-1].content[0]
    assert isinstance(tool_result, ToolResult)
    assert tool_result.content == START.isoformat()
    assert not tool_result.is_error


def test_unknown_tool_becomes_an_error_result_not_a_crash(clock, trace):
    provider = FakeProvider([call_tool("launch_rocket", {}), say("Sorry, I can't do that.")])
    result = run_turn(Conversation(), "Launch!", provider, [], trace, "sys")
    assert result.text == "Sorry, I can't do that."
    tool_result = provider.requests[1].messages[-1].content[0]
    assert tool_result.is_error
    assert "launch_rocket" in tool_result.content


def test_failing_tool_becomes_an_error_result(clock, trace):
    from harness.providers.base import ToolSpec
    from harness.tools import Tool

    def broken(_input):
        raise ValueError("calendar offline")

    broken_tool = Tool(ToolSpec("broken", "always fails", {"type": "object"}), broken)
    provider = FakeProvider([call_tool("broken", {}), say("The calendar is down.")])
    run_turn(Conversation(), "Book it", provider, [broken_tool], trace, "sys")
    tool_result = provider.requests[1].messages[-1].content[0]
    assert tool_result.is_error
    assert "calendar offline" in tool_result.content


def test_step_cap_stops_a_looping_model_and_says_so(clock, trace):
    looping = [call_tool("get_current_time", {}, call_id=f"c{i}") for i in range(10)]
    provider = FakeProvider(looping)
    result = run_turn(
        Conversation(), "Loop", provider, [current_time_tool(clock)], trace, "sys", max_steps=3
    )
    assert result.reason == "step_cap"
    assert result.steps == 3
    assert "stopped" in result.text
    assert len(provider.requests) == 3


def test_conversation_history_carries_across_turns(clock, trace):
    provider = FakeProvider([say("Nice to meet you."), say("You said your name earlier.")])
    conversation = Conversation()
    run_turn(conversation, "I'm Sam.", provider, [], trace, "sys")
    run_turn(conversation, "What's my name?", provider, [], trace, "sys")
    # The second request includes the first exchange: user, assistant, user.
    assert len(provider.requests[1].messages) == 3


def test_trace_records_the_whole_turn_in_order(clock, trace):
    provider = FakeProvider([call_tool("get_current_time", {}), say("Done.")])
    run_turn(Conversation(), "Time?", provider, [current_time_tool(clock)], trace, "sys")

    events = read_trace(trace.path)
    types = [e["type"] for e in events]
    assert types == [
        "user_message",
        "model_request",
        "model_response",
        "tool_call",
        "tool_result",
        "model_request",
        "model_response",
        "turn_finished",
    ]
    assert [e["seq"] for e in events] == list(range(1, 9))
    assert all(e["time"] == START.isoformat() for e in events)  # the fixed clock
    assert events[2]["data"]["model_id"] == "fake-scripted"


def test_fake_provider_refuses_to_invent_responses(clock, trace):
    provider = FakeProvider([call_tool("get_current_time", {})])  # no second response
    with pytest.raises(ScriptExhausted):
        run_turn(Conversation(), "Time?", provider, [current_time_tool(clock)], trace, "sys")


def test_fixed_clock_moves_only_when_told(clock):
    assert clock.now() == START
    clock.advance(days=1)
    assert clock.now() == datetime(2026, 12, 2, 9, 0, tzinfo=UTC)
