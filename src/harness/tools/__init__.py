"""Tools: things the agent can do. Increment 1 has only a harmless example tool.

A Tool pairs what the model sees (a ToolSpec: name, description, input schema) with the
Python function the harness runs. The model never runs anything itself; it only asks.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from harness.clock import Clock
from harness.providers.base import ToolSpec


@dataclass(frozen=True)
class Tool:
    spec: ToolSpec
    run: Callable[[dict[str, Any]], str]  # takes the model's input, returns text for the model


def current_time_tool(clock: Clock) -> Tool:
    """Tells the model the harness's current time. Read-only, so always safe to run."""
    return Tool(
        spec=ToolSpec(
            name="get_current_time",
            description="Returns the current date and time in UTC, in ISO 8601 format.",
            input_schema={"type": "object", "properties": {}, "additionalProperties": False},
        ),
        run=lambda _input: clock.now().isoformat(),
    )
