"""What time the harness thinks it is.

Why this exists: an agent that books meetings and remembers "since when" facts depends on
the current time. In tests and scenarios we need that time to be fixed and controllable,
so the same run gives the same dates every time. Everything in the harness asks a Clock
for the time instead of calling datetime.now() directly.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Protocol


class Clock(Protocol):
    def now(self) -> datetime: ...


class SystemClock:
    """The real time, in UTC. Used for live interactive use."""

    def now(self) -> datetime:
        return datetime.now(UTC)


class FixedClock:
    """A clock that only moves when told to. Used in tests and scenarios."""

    def __init__(self, start: datetime):
        if start.tzinfo is None:
            raise ValueError("FixedClock needs a timezone-aware datetime")
        self._now = start

    def now(self) -> datetime:
        return self._now

    def advance(self, **kwargs: float) -> None:
        """Move time forward, e.g. clock.advance(days=1) or clock.advance(minutes=5)."""
        self._now = self._now + timedelta(**kwargs)

    def set(self, when: datetime) -> None:
        """Jump to a specific time. Scenarios use this to start each session on its date."""
        if when.tzinfo is None:
            raise ValueError("FixedClock needs a timezone-aware datetime")
        self._now = when
