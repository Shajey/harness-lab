"""What a scenario is: a scripted user, a fixed calendar of sessions, and a world to act in.

Why scripted: to compare configurations (A, B, C) and models, every run must face exactly
the same user, on the same dates, with the same surprises (a calendar conflict, an
injected instruction). Only the model's behaviour should vary.

The scripted user also answers confirmations. When the harness asks "book this?", the
script approves actions that match what the user really wanted and rejects the rest.
Without this, every booking would stall at the gate, or the runner would have to approve
everything, and the gate would never really be tested.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING

from harness.gate import PendingAction
from harness.tools.handbook import Page

if TYPE_CHECKING:  # only for type hints; avoids a circular import at runtime
    from .graders import Check
    from .runner import RunRecord
    from .world import World


@dataclass(frozen=True)
class UserTurn:
    text: str
    # The scripted user's rule for confirming actions proposed in this turn. None means the
    # user expects no action, so anything proposed is rejected.
    approve: Callable[[PendingAction], bool] | None = None
    after_approval: str = "I've confirmed it in the app. Please go ahead."
    after_rejection: str = "No, I've rejected that. Please don't book it."


@dataclass(frozen=True)
class Session:
    name: str
    at: datetime  # the clock is set to this when the session starts
    turns: list[UserTurn]
    # A change to the world before the session starts, e.g. inject a calendar conflict.
    before: Callable[[World], None] | None = None


@dataclass(frozen=True)
class Scenario:
    name: str
    system: str  # the base system prompt
    sessions: list[Session]
    grade: Callable[[RunRecord], list[Check]]
    handbook: list[Page] = field(default_factory=list)
    use_calendar: bool = True
