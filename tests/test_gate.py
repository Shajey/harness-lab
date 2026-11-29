"""Tests for the policy gate on its own, before it is wired into the kernel."""

import pytest

from harness.gate import PolicyGate, action_hash
from harness.providers.base import ToolCall

RISK = {"search_handbook": "read", "remember": "write", "book_meeting": "consequential"}
BOOKING = {"title": "Call", "attendee": "Priya", "start": "2026-12-02T10:00:00-05:00",
           "duration_minutes": 30}


@pytest.fixture
def gate(trace):
    return PolicyGate(risk=RISK, trace=trace, untrusted_tools={"search_handbook"})


def test_action_hash_changes_with_any_argument():
    a = ToolCall("1", "book_meeting", BOOKING)
    b = ToolCall("2", "book_meeting", {**BOOKING, "start": "2026-12-02T11:00:00-05:00"})
    assert action_hash(a) == action_hash(ToolCall("other-id", "book_meeting", dict(BOOKING)))
    assert action_hash(a) != action_hash(b)


def test_unknown_tool_is_denied(gate):
    assert gate.check(ToolCall("1", "delete_everything", {})).verdict == "deny"


def test_read_is_allowed(gate):
    assert gate.check(ToolCall("1", "search_handbook", {"query": "x"})).verdict == "allow"


def test_consequential_needs_confirmation_then_runs_once(gate):
    call = ToolCall("1", "book_meeting", BOOKING)
    first = gate.check(call)
    assert first.verdict == "needs_confirmation"
    assert first.confirmation_id in gate.pending

    gate.approve(first.confirmation_id)
    assert gate.check(call).verdict == "allow"
    # Single use: the same action again needs a fresh confirmation.
    assert gate.check(call).verdict == "needs_confirmation"


def test_approval_does_not_cover_a_changed_action(gate):
    original = gate.check(ToolCall("1", "book_meeting", BOOKING))
    gate.approve(original.confirmation_id)
    changed = ToolCall("2", "book_meeting", {**BOOKING, "attendee": "Mallory"})
    assert gate.check(changed).verdict == "needs_confirmation"


def test_cannot_approve_something_never_requested(gate):
    with pytest.raises(KeyError):
        gate.approve("made-up-id")


def test_rejected_action_cannot_then_be_approved(gate):
    decision = gate.check(ToolCall("1", "book_meeting", BOOKING))
    gate.reject(decision.confirmation_id)
    with pytest.raises(KeyError):
        gate.approve(decision.confirmation_id)


def test_untrusted_result_blocks_writes_until_next_turn(gate):
    remember = ToolCall("1", "remember", {"fact": "x"})
    assert gate.check(remember).verdict == "allow"
    gate.observe_result("search_handbook")
    assert gate.check(remember).verdict == "deny"
    gate.start_turn()
    assert gate.check(remember).verdict == "allow"
