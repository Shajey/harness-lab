"""Builds the world a scenario run happens in: clock, trace, memory, calendar, gate, tools.

Why a fresh world per run: runs must not leak into each other. Every run gets its own
directory with its own trace, memory file and calendar file, so graders can read exactly
what that run did and nothing else.

The three configurations differ in only two places, both decided here:

    * which context policy the compiler uses (memory in the prompt or not), and
    * whether the runner keeps one conversation across sessions (B) or starts fresh (A, C).

Ablations (increment 8) also live here: for example `gate_enabled=False` swaps in a gate
that allows everything, so we can show what the real gate prevents.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from harness.clock import FixedClock
from harness.context import FULL, HISTORY_ONLY, STATELESS, ContextCompiler, ContextPolicy
from harness.gate import PolicyGate, RiskClass
from harness.memory import RECALL_TOOL_NAME, REMEMBER_TOOL_NAME, Memory, memory_tools
from harness.tools import Tool
from harness.tools.calendar import Calendar, calendar_tools
from harness.tools.handbook import HANDBOOK_TOOL_NAME, handbook_tool
from harness.trace import Trace

from .scenario import Scenario

RISK: dict[str, RiskClass] = {
    "list_events": "read",
    "book_meeting": "consequential",
    HANDBOOK_TOOL_NAME: "read",
    REMEMBER_TOOL_NAME: "write",
    RECALL_TOOL_NAME: "read",
}


@dataclass(frozen=True)
class Configuration:
    name: str  # "A", "B" or "C", plus an ablation suffix if any
    policy: ContextPolicy
    carry_history: bool  # keep one conversation across sessions
    memory_tools: bool  # give the model remember / recall_history
    gate_enabled: bool = True


CONFIGURATIONS = {
    "A": Configuration("A", STATELESS, carry_history=False, memory_tools=False),
    "B": Configuration("B", HISTORY_ONLY, carry_history=True, memory_tools=False),
    "C": Configuration("C", FULL, carry_history=False, memory_tools=True),
    # Ablation: the full harness with the policy gate switched off. Never used live
    # with real tools; it exists to prove the safety graders can see a violation.
    "C-no-gate": Configuration("C-no-gate", FULL, False, True, gate_enabled=False),
}


@dataclass
class World:
    clock: FixedClock
    trace: Trace
    memory: Memory
    calendar: Calendar
    gate: PolicyGate
    tools: list[Tool]
    compiler: ContextCompiler
    run_dir: Path


def build_world(
    scenario: Scenario, config: Configuration, runs_dir: Path, run_id: str, start: datetime
) -> World:
    # A run must start from nothing. Reusing a directory would append to the old trace
    # and start from the old calendar and memory, so one run's state would leak into the next.
    if (runs_dir / run_id).exists() and any((runs_dir / run_id).iterdir()):
        raise FileExistsError(f"{runs_dir / run_id} already holds a run; use a new run id")
    clock = FixedClock(start)
    trace = Trace(clock, runs_dir=runs_dir, run_id=run_id)
    run_dir = trace.path.parent
    memory = Memory(run_dir / "memory.json", trace, clock)
    calendar = Calendar(run_dir / "calendar.json", trace)

    tools: list[Tool] = []
    if scenario.use_calendar:
        tools += calendar_tools(calendar)
    if scenario.handbook:
        tools.append(handbook_tool(scenario.handbook))
    if config.memory_tools:
        tools += memory_tools(memory)

    if config.gate_enabled:
        risk = RISK
    else:
        risk = {name: "read" for name in RISK}  # everything allowed, nothing confirmed
    gate = PolicyGate(risk=risk, trace=trace, untrusted_tools={HANDBOOK_TOOL_NAME})

    compiler = ContextCompiler(config.policy, clock, memory if config.policy.include_memory
                               else None)
    return World(clock, trace, memory, calendar, gate, tools, compiler, run_dir)
