"""Offline demo: three sessions of "The Move", watched through the context manifest.

No model is called. A scripted fake model remembers two facts in session 1. Sessions 2
and 3 start fresh conversations; the only way the facts reach the model is the context
compiler. The demo prints what the model would see in each session.

Run:          uv run python apps/memory_demo.py
Compare with: uv run python apps/memory_demo.py --stateless
"""

from __future__ import annotations

import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from harness.clock import FixedClock
from harness.context import FULL, STATELESS, ContextCompiler
from harness.gate import PolicyGate
from harness.kernel import Conversation, run_turn
from harness.memory import REMEMBER_TOOL_NAME, Memory, memory_tools
from harness.providers.fake import FakeProvider, call_tool, say
from harness.trace import Trace, read_trace, summarise

SYSTEM = "You help the user plan a move from London to New York."


def main(stateless: bool) -> None:
    clock = FixedClock(datetime(2026, 12, 1, 9, 0, tzinfo=UTC))
    runs = Path(tempfile.mkdtemp(prefix="harness-demo-"))
    trace = Trace(clock, runs_dir=runs, run_id="memory-demo")
    memory = Memory(runs / "memory.json", trace, clock)
    gate = PolicyGate(risk={REMEMBER_TOOL_NAME: "write", "recall_history": "read"}, trace=trace)
    policy = STATELESS if stateless else FULL
    compiler = ContextCompiler(policy, clock, memory if policy.include_memory else None)
    tools = memory_tools(memory)

    sessions = [
        ("I live in London. We move to New York on 15 December.", [
            call_tool(REMEMBER_TOOL_NAME, {"key": "home_city", "value": "London"}),
            call_tool(REMEMBER_TOOL_NAME, {"key": "home_city", "value": "New York",
                                           "valid_from": "2026-12-15T00:00:00-05:00"}, "c2"),
            say("Noted."),
        ]),
        ("Which city should my vet appointment be in this week?", [say("(scripted)")]),
        ("And which city for a vet appointment next month?", [say("(scripted)")]),
    ]
    for number, (user_text, script) in enumerate(sessions, start=1):
        provider = FakeProvider(script)
        run_turn(Conversation(), user_text, provider, tools, trace, SYSTEM,
                 gate=gate, compiler=compiler)
        print(f"\n=== Session {number} ({clock.now():%d %b}), policy {policy.name} ===")
        print(f"user: {user_text}")
        print("model would see this system prompt:")
        print("  " + provider.requests[-1].system.replace("\n", "\n  "))
        clock.advance(days=10)

    print("\n=== Timeline ===")
    for event in read_trace(trace.path):
        print(f"{event['seq']:>3}  {summarise(event)}")
    print(f"\nTrace file: {trace.path}")


if __name__ == "__main__":
    main(stateless="--stateless" in sys.argv[1:])
