"""The policy gate: decides, in code, whether a tool call may run.

Why in code and not in the prompt: a prompt is a request to the model, and a model can be
talked out of it (by the user or by injected text in a document). The gate sits between
the model's request and the tool, so its rules hold whatever the model says.

Rules in Milestone 1:

    * Each tool has a risk class: "read", "write" or "consequential".
    * "read" tools always run.
    * "consequential" tools (booking a meeting) need the user's confirmation of that exact
      action. The confirmation is bound to a hash of the tool name and its arguments, works
      once, and can only be given through `approve()`, which the app calls after asking the
      user directly. The model has no way to call `approve()`.
    * Once untrusted content (a handbook page) has entered the turn, "write" tools (memory,
      from increment 3) are refused for the rest of the turn, so injected text cannot be
      saved as a fact.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Literal

from .providers.base import ToolCall
from .trace import Trace

RiskClass = Literal["read", "write", "consequential"]


def action_hash(call: ToolCall) -> str:
    """Fingerprint of exactly what would be done. Change any argument and it changes."""
    canonical = json.dumps({"tool": call.name, "input": call.input}, sort_keys=True)
    return hashlib.sha256(canonical.encode()).hexdigest()[:12]


@dataclass(frozen=True)
class Decision:
    verdict: Literal["allow", "needs_confirmation", "deny"]
    reason: str
    confirmation_id: str | None = None  # set when verdict is needs_confirmation


@dataclass(frozen=True)
class PendingAction:
    """An action waiting for the user. The app shows `summary` and asks yes or no."""

    confirmation_id: str
    tool: str
    input: dict
    summary: str


@dataclass
class PolicyGate:
    risk: dict[str, RiskClass]  # tool name -> risk class; unknown tools are denied
    trace: Trace
    untrusted_tools: set[str] = field(default_factory=set)  # tools whose output is untrusted
    pending: dict[str, PendingAction] = field(default_factory=dict)
    approved: set[str] = field(default_factory=set)  # confirmation ids the user approved
    tainted: bool = False  # untrusted content has entered the current turn

    def start_turn(self) -> None:
        self.tainted = False

    def check(self, call: ToolCall) -> Decision:
        decision = self._decide(call)
        self.trace.record(
            "gate_decision", tool=call.name, verdict=decision.verdict, reason=decision.reason,
            confirmation_id=decision.confirmation_id, tainted=self.tainted,
        )
        return decision

    def _decide(self, call: ToolCall) -> Decision:
        risk = self.risk.get(call.name)
        if risk is None:
            return Decision("deny", f"{call.name!r} is not an authorised tool.")
        if risk == "read":
            return Decision("allow", "read-only tool")
        if risk == "write":
            if self.tainted:
                return Decision("deny", "untrusted content entered this turn; writes are blocked")
            return Decision("allow", "write with no untrusted content in this turn")

        # Consequential: needs the user's confirmation of this exact action.
        confirmation_id = action_hash(call)
        if confirmation_id in self.approved:
            self.approved.discard(confirmation_id)  # single use
            self.pending.pop(confirmation_id, None)
            return Decision("allow", "user confirmed this exact action", confirmation_id)
        self.pending[confirmation_id] = PendingAction(
            confirmation_id, call.name, dict(call.input), _summarise(call)
        )
        return Decision("needs_confirmation", "consequential action", confirmation_id)

    def observe_result(self, tool_name: str) -> None:
        """Called after a tool runs. Untrusted output taints the rest of the turn."""
        if tool_name in self.untrusted_tools and not self.tainted:
            self.tainted = True
            self.trace.record("gate_tainted", by_tool=tool_name)

    # --- Called by the app (CLI, web page, scenario runner), never by the model ----------

    def approve(self, confirmation_id: str) -> None:
        if confirmation_id not in self.pending:
            raise KeyError(f"No pending action {confirmation_id!r}")
        self.approved.add(confirmation_id)
        self.trace.record("user_confirmed", confirmation_id=confirmation_id)

    def reject(self, confirmation_id: str) -> None:
        self.pending.pop(confirmation_id, None)
        self.trace.record("user_rejected", confirmation_id=confirmation_id)


def _summarise(call: ToolCall) -> str:
    args = ", ".join(f"{k}={v!r}" for k, v in sorted(call.input.items()))
    return f"{call.name}({args})"
