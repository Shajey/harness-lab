"""The state boundary: the one way the harness changes anything in the world.

Why this exists: when an agent "books a meeting", something real must change, and we
must be able to prove what changed. Every change goes through StateStore.mutate, which:

    1. records an `intent` event in the trace (what we are about to do),
    2. writes the new state to a temporary file and renames it into place
       (a rename is atomic: readers see the old file or the new one, never half of each),
    3. records `committed` (with hashes of the state before and after) or `failed`.

An intent with no matching commit in the trace means something went wrong mid-way, and
that is visible rather than silent. The state file, not the trace, is the source of truth.
"""

from __future__ import annotations

import hashlib
import json
import os
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .trace import Trace

State = dict[str, Any]


def state_hash(state: State) -> str:
    """A short fingerprint of the state. Same state, same hash; any change, different hash."""
    canonical = json.dumps(state, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()[:16]


class StateStore:
    """One JSON file of state (for example the calendar), changed only through mutate()."""

    def __init__(self, path: Path, trace: Trace, initial: State | None = None):
        self.path = path
        self.trace = trace
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self._write(initial or {})
        # Tests set this to simulate a crash after the intent is recorded.
        self.fail_next_write = False

    def read(self) -> State:
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)

    def mutate(self, operation: str, change: Callable[[State], State], **details: Any) -> State:
        """Apply `change` to the current state and save the result, recording every step."""
        op_id = uuid.uuid4().hex[:8]
        before = self.read()
        self.trace.record(
            "state_intent", op_id=op_id, store=self.path.name, operation=operation, **details
        )
        try:
            after = change(json.loads(json.dumps(before)))  # change a copy, never the original
            if self.fail_next_write:
                self.fail_next_write = False
                raise OSError("simulated write failure")
            self._write(after)
        except Exception as exc:
            self.trace.record(
                "state_failed", op_id=op_id, error=f"{type(exc).__name__}: {exc}",
                hash_unchanged=state_hash(before),
            )
            raise
        self.trace.record(
            "state_committed", op_id=op_id, hash_before=state_hash(before),
            hash_after=state_hash(after),
        )
        return after

    def _write(self, state: State) -> None:
        tmp = self.path.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2, sort_keys=True)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.path)  # atomic on macOS and Linux
