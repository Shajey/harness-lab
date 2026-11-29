"""The context compiler: decides what the model sees on each call, and writes down why.

Why this exists: the model knows nothing except what is in the request. Everything a
harness "remembers" only matters if it reaches the request, and everything in the request
costs money and attention. So one place decides what goes in, and every call leaves a
manifest in the trace: which sections, how big, which facts, which turns were dropped.
When an answer is wrong, the manifest tells you whether the model lacked the information
or had it and misused it. Those are different bugs with different fixes.

What goes into a request, in order:

    1. The base system prompt (fixed instructions).
    2. The current time, from the harness clock (the model has no clock of its own).
    3. If memory is on: facts true now, then planned changes (facts valid in the future).
    4. The conversation, optionally cut to the last N user turns.

The stable parts come first and the changing parts last. That order will matter for
prompt caching in later increments, where a stable prefix is billed at a discount.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .budget import estimate_input_tokens
from .clock import Clock
from .memory import Fact, Memory
from .providers.base import Message, ModelRequest, Text, ToolSpec


@dataclass(frozen=True)
class ContextPolicy:
    """The knobs an experiment turns. The A, B, C configurations differ only here and in
    whether the scenario runner keeps one conversation across sessions."""

    name: str
    include_memory: bool
    history_turns: int | None = None  # None keeps every turn; 1 keeps only the current one


# The three configurations from the charter. Carrying the conversation across sessions
# (B) is the scenario runner's job; the compiler only sees the conversation it is given.
STATELESS = ContextPolicy("A-stateless", include_memory=False)
HISTORY_ONLY = ContextPolicy("B-history", include_memory=False)
FULL = ContextPolicy("C-full", include_memory=True, history_turns=6)


@dataclass(frozen=True)
class Section:
    name: str
    text: str
    reason: str  # why it was included: shown in the manifest, not sent to the model


@dataclass
class Manifest:
    """A record of one compiled request. Goes to the trace as `context_compiled`."""

    policy: str
    sections: list[dict[str, Any]] = field(default_factory=list)
    facts_now: list[str] = field(default_factory=list)
    facts_upcoming: list[str] = field(default_factory=list)
    turns_total: int = 0
    turns_included: int = 0
    messages_dropped: int = 0
    estimated_input_tokens: int = 0


class ContextCompiler:
    def __init__(self, policy: ContextPolicy, clock: Clock, memory: Memory | None = None):
        if policy.include_memory and memory is None:
            raise ValueError(f"Policy {policy.name} needs a Memory")
        self.policy = policy
        self.clock = clock
        self.memory = memory

    def compile(
        self, base_system: str, messages: list[Message], tools: list[ToolSpec]
    ) -> tuple[ModelRequest, Manifest]:
        manifest = Manifest(policy=self.policy.name)
        sections = self._system_sections(base_system, manifest)
        kept = self._window(messages, manifest)

        system = "\n\n".join(section.text for section in sections)
        request = ModelRequest(system=system, messages=kept, tools=list(tools))
        manifest.sections = [
            {"name": s.name, "chars": len(s.text), "reason": s.reason} for s in sections
        ]
        manifest.estimated_input_tokens = estimate_input_tokens(request)
        return request, manifest

    # --- System prompt -------------------------------------------------------------

    def _system_sections(self, base_system: str, manifest: Manifest) -> list[Section]:
        now = self.clock.now()
        sections = [
            Section("base", base_system, "fixed instructions"),
            Section(
                "time",
                f"## Current time\n{now.isoformat()}",
                "the model has no clock; dates are wrong without this",
            ),
        ]
        if not (self.policy.include_memory and self.memory is not None):
            return sections

        facts_now = self.memory.current_facts(now)
        upcoming = self.memory.upcoming_facts(now)
        manifest.facts_now = [f.key for f in facts_now]
        manifest.facts_upcoming = [f.key for f in upcoming]
        if facts_now:
            sections.append(
                Section(
                    "facts_now",
                    "## What you know about the user (true now)\n" + _bullets(facts_now),
                    "facts valid at the current time",
                )
            )
        if upcoming:
            sections.append(
                Section(
                    "facts_upcoming",
                    "## Planned changes (not true yet)\n" + _bullets(upcoming),
                    "future facts, so the model can plan around them",
                )
            )
        return sections

    # --- Conversation window -------------------------------------------------------

    def _window(self, messages: list[Message], manifest: Manifest) -> list[Message]:
        """Keep the last N user turns. Cuts only at the start of a turn, so a tool call is
        never separated from its result (the API rejects a request where that happens)."""
        starts = [i for i, m in enumerate(messages) if _starts_turn(m)]
        manifest.turns_total = len(starts)
        limit = self.policy.history_turns
        if limit is None or len(starts) <= limit:
            manifest.turns_included = len(starts)
            return list(messages)
        cut = starts[-limit]
        manifest.turns_included = limit
        manifest.messages_dropped = cut
        return list(messages[cut:])


def _starts_turn(message: Message) -> bool:
    """A turn starts with a user message that has text (tool results are user-role too)."""
    return message.role == "user" and any(isinstance(b, Text) for b in message.content)


def _bullets(facts: list[Fact]) -> str:
    return "\n".join(
        f"- {f.key}: {f.value} (true from {f.valid_from}; source: {f.source})" for f in facts
    )
