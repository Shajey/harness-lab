"""The decision log: what Shajey decided, when, why, and from which council.

Why it exists: a council is only useful over time if it remembers. Each decision is saved
with its date, reason and the council it came from, and later councils see the log, so
members start from what is already settled instead of re-arguing it.

Design choices:
    * Append-only, like temporal memory. A changed mind is a new decision that names the
      one it `revises`; the old one stays, so "what did we decide on Monday, and why did
      it change?" can always be answered.
    * Written through the state boundary, so every decision has an intent and a commit in
      the trace, like any other change to the world.
    * Only Shajey writes decisions (through the `council decide` command). Members and the
      chair advise; nothing they write becomes a decision on its own.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path

from harness.clock import Clock
from harness.state import StateStore
from harness.trace import Trace


@dataclass(frozen=True)
class Decision:
    decision_id: str  # D1, D2, ...
    council_id: str  # the council run that informed it ("" if decided without one)
    question: str
    decision: str  # Shajey's words
    reason: str  # Shajey's words
    decided_at: str  # ISO time, from the clock
    revises: str | None = None  # decision_id this one replaces, if any


class DecisionLog:
    def __init__(self, path: Path, trace: Trace, clock: Clock):
        self.store = StateStore(path, trace, initial={"decisions": []})
        self.clock = clock

    def all(self) -> list[Decision]:
        return [Decision(**d) for d in self.store.read()["decisions"]]

    def get(self, decision_id: str) -> Decision:
        for d in self.all():
            if d.decision_id == decision_id:
                return d
        raise KeyError(f"No decision {decision_id!r}")

    def record(self, council_id: str, question: str, decision: str, reason: str,
               revises: str | None = None) -> Decision:
        if revises is not None:
            self.get(revises)  # fail early on a typo rather than store a broken link
        new = Decision(
            decision_id=f"D{len(self.all()) + 1}",
            council_id=council_id,
            question=question,
            decision=decision,
            reason=reason,
            decided_at=self.clock.now().isoformat(timespec="minutes"),
            revises=revises,
        )

        def append(state: dict) -> dict:
            state["decisions"].append(asdict(new))
            return state

        self.store.mutate("record_decision", append, decision=asdict(new))
        return new

    def current(self) -> list[Decision]:
        """Decisions still in force: every decision not revised by a later one."""
        revised = {d.revises for d in self.all() if d.revises}
        return [d for d in self.all() if d.decision_id not in revised]

    def as_text(self) -> str:
        """The current decisions, as they are shown to members in a brief."""
        return "\n".join(
            f"- {d.decision_id} ({d.decided_at[:10]}): {d.question} -> {d.decision}. "
            f"Reason: {d.reason}"
            for d in self.current()
        )
