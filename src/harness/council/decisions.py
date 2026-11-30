"""The decision log: what Shajey decided, when, why, and whose ideas shaped it.

Why this exists: a council is only better than a fresh chat if it remembers. Each decision
is stored with its topic, its reason and its sources, and later councils receive the
current decisions in their brief, so members start from what is already settled.

Design (see ADR-0005):

    * Append-only, like temporal memory. Revising a decision adds a new entry for the same
      topic; the old one stays in the history with the date it was replaced.
    * The current decision for a topic is the latest entry for that topic.
    * Only the app writes here, after Shajey chooses. No model has a tool that can write a
      decision, so nothing a member says can record one.
    * Writes go through the state boundary, so each one has an intent and a commit in the
      trace.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path

from harness.clock import Clock
from harness.state import StateStore
from harness.trace import Trace


@dataclass(frozen=True)
class Decision:
    topic: str  # short name for what was decided, e.g. "memory-store"
    decision: str  # what Shajey decided, in their words or the chosen option's title
    reason: str  # why, in Shajey's words
    decided_at: str  # ISO time, from the harness clock
    council_id: str  # the council that produced it (its trace is runs/<council_id>/)
    question: str  # the question the council was asked
    sources: list[str]  # members whose points the chosen option came from, e.g. ["Claude"]


class DecisionLog:
    def __init__(self, path: Path, trace: Trace, clock: Clock):
        self.store = StateStore(path, trace, initial={"decisions": []})
        self.clock = clock

    def record(
        self, topic: str, decision: str, reason: str, council_id: str, question: str,
        sources: list[str],
    ) -> Decision:
        entry = Decision(
            topic=topic, decision=decision, reason=reason,
            decided_at=self.clock.now().isoformat(), council_id=council_id,
            question=question, sources=list(sources),
        )

        def append(state: dict) -> dict:
            state["decisions"].append(asdict(entry))
            return state

        self.store.mutate("record_decision", append, decision=asdict(entry))
        return entry

    def all(self) -> list[Decision]:
        return [Decision(**d) for d in self.store.read()["decisions"]]

    def history(self, topic: str) -> list[Decision]:
        """Every decision ever made on `topic`, oldest first."""
        return [d for d in self.all() if d.topic == topic]

    def current(self, limit: int | None = None) -> list[Decision]:
        """The latest decision per topic, most recent first."""
        latest: dict[str, Decision] = {}
        for decision in self.all():  # in recording order, so later entries replace earlier
            latest[decision.topic] = decision
        ordered = sorted(latest.values(), key=lambda d: d.decided_at, reverse=True)
        return ordered[:limit] if limit is not None else ordered
