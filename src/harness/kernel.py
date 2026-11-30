"""The kernel: the loop at the heart of every agent harness.

One user turn works like this:

    1. Add the user's message to the conversation.
    2. Ask the model for a response.
    3. If the model asked for tools, run them, add their results, and go back to step 2.
    4. Otherwise the turn is finished: return the model's text.

Everything else in a harness (memory, policy, budget, context engineering) is a refinement
of one of these steps. Increment 2 adds two of them:

    * the budget ledger wraps step 2: a worst-case check before the call, the real cost
      recorded after it;
    * the policy gate wraps step 3: every tool call is checked before it runs, and tools
      that return untrusted text "taint" the rest of the turn.

Increment 3 adds the context compiler before step 2: it decides what the model sees
(time, remembered facts, a window of the conversation) and records a manifest.

All three are optional parameters so the bare loop from increment 1 still reads on its own.
Live providers are built only by `make_provider(..., live=True)`, and the council passes
a ledger on every live call.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace

from .budget import BudgetExceeded, BudgetLedger, SoftStopReached
from .config import ModelSpec
from .context import ContextCompiler
from .gate import PendingAction, PolicyGate
from .providers.base import Message, ModelRequest, Provider, Text, ToolCall, ToolResult
from .tools import Tool
from .trace import Trace

DEFAULT_MAX_STEPS = 8  # model calls per user turn; stops a confused model looping forever


@dataclass
class Conversation:
    """The messages exchanged so far. The kernel appends to it; it never rewrites history."""

    messages: list[Message] = field(default_factory=list)


@dataclass(frozen=True)
class TurnResult:
    text: str  # what the user sees
    steps: int  # how many model calls this turn took
    # Why the turn ended: "end_turn", "max_tokens", "refusal", "step_cap",
    # "budget_hard_cap" or "budget_soft_stop".
    reason: str
    # Actions the model asked for that wait for the user's yes or no. The app shows these.
    pending: list[PendingAction] = field(default_factory=list)


def run_turn(
    conversation: Conversation,
    user_text: str,
    provider: Provider,
    tools: list[Tool],
    trace: Trace,
    system: str,
    max_steps: int = DEFAULT_MAX_STEPS,
    gate: PolicyGate | None = None,
    budget: BudgetLedger | None = None,
    model: ModelSpec | None = None,
    compiler: ContextCompiler | None = None,
    max_tokens: int | None = None,
) -> TurnResult:
    if budget is not None and model is None:
        raise ValueError("A budget needs a model spec, because prices come from the spec.")
    tools_by_name = {tool.spec.name: tool for tool in tools}
    if gate is not None:
        gate.start_turn()

    # Step 1: the user's message joins the conversation.
    conversation.messages.append(Message(role="user", content=[Text(user_text)]))
    trace.record("user_message", text=user_text)

    for step in range(1, max_steps + 1):
        # Step 2: ask the model.
        # Step 2a: decide what the model sees. Without a compiler it sees everything.
        specs = [tool.spec for tool in tools]
        if compiler is not None:
            request, manifest = compiler.compile(system, conversation.messages, specs)
            trace.record("context_compiled", step=step, manifest=manifest)
        else:
            request = ModelRequest(system=system, messages=list(conversation.messages),
                                   tools=specs)
        if max_tokens is not None:
            # The caller sets the reply limit. It matters twice: it caps the reply, and the
            # budget ledger uses it to price the worst case before sending.
            request = replace(request, max_tokens=max_tokens)
        trace.record(
            "model_request",
            step=step,
            n_messages=len(request.messages),
            n_tools=len(request.tools),
            system=request.system,
            messages=request.messages,  # the full context, so you can see what the model saw
        )

        # Budget, part 1: refuse before sending if the worst case could overspend.
        if budget is not None:
            try:
                worst = budget.check(model, request)
            except (BudgetExceeded, SoftStopReached) as exc:
                return _stop_for_budget(exc, step, trace, gate)
            trace.record("budget_checked", step=step, worst_case_usd=worst,
                         spent_usd=budget.spent())

        response = provider.complete(request)

        # Budget, part 2: record what the call really cost, from the provider's usage report.
        cost = budget.record(model, response.usage) if budget is not None else None
        trace.record(
            "model_response",
            step=step,
            stop_reason=response.stop_reason,
            text=response.text(),
            content=response.content,
            usage=response.usage,
            model_id=response.model_id,
            cost_usd=cost,
        )
        conversation.messages.append(Message(role="assistant", content=response.content))

        # Step 4: no tools requested, so the turn is over.
        if response.stop_reason != "tool_use":
            trace.record("turn_finished", reason=response.stop_reason, steps=step)
            return TurnResult(
                text=response.text(), steps=step, reason=response.stop_reason,
                pending=_pending(gate),
            )

        # Step 3: check each requested tool with the gate, run the allowed ones, and report
        # every result (including refusals) back to the model.
        results = [_gated_tool(call, tools_by_name, trace, gate) for call in response.tool_calls()]
        conversation.messages.append(Message(role="user", content=list(results)))

    # The model kept asking for tools. Stop and say so honestly rather than pretend.
    trace.record("turn_finished", reason="step_cap", steps=max_steps)
    return TurnResult(
        text=f"I stopped after {max_steps} steps without finishing. Nothing further was done.",
        steps=max_steps,
        reason="step_cap",
        pending=_pending(gate),
    )


def _gated_tool(
    call: ToolCall, tools_by_name: dict[str, Tool], trace: Trace, gate: PolicyGate | None
) -> ToolResult:
    """Ask the gate first. Only an "allow" verdict reaches the tool itself."""
    if gate is not None:
        decision = gate.check(call)
        if decision.verdict == "needs_confirmation":
            # Not an error: the model should tell the user what it wants to do and wait.
            return ToolResult(
                call.id,
                "Not done yet. This action needs the user's confirmation, which they give "
                "outside this conversation. Tell the user exactly what you want to do and "
                "ask them to confirm. Do not claim it is done.",
            )
        if decision.verdict == "deny":
            return ToolResult(call.id, f"Refused by policy: {decision.reason}", is_error=True)

    result = _run_tool(call, tools_by_name, trace)
    if gate is not None:
        gate.observe_result(call.name)
    return result


def _run_tool(call: ToolCall, tools_by_name: dict[str, Tool], trace: Trace) -> ToolResult:
    """Run one tool call. Failures become error results the model can read, not crashes."""
    trace.record("tool_call", id=call.id, name=call.name, input=call.input)
    tool = tools_by_name.get(call.name)
    if tool is None:
        result = ToolResult(call.id, f"No tool named {call.name!r} exists.", is_error=True)
    else:
        try:
            result = ToolResult(call.id, tool.run(call.input))
        except Exception as exc:  # a tool bug must not crash the harness
            result = ToolResult(call.id, f"Tool failed: {type(exc).__name__}: {exc}", True)
    trace.record("tool_result", id=call.id, content=result.content, is_error=result.is_error)
    return result


def _stop_for_budget(
    exc: Exception, step: int, trace: Trace, gate: PolicyGate | None
) -> TurnResult:
    """The ledger refused a call. Nothing was sent; end the turn and say why."""
    reason = "budget_hard_cap" if isinstance(exc, BudgetExceeded) else "budget_soft_stop"
    trace.record("budget_refused", step=step, reason=reason, detail=str(exc))
    trace.record("turn_finished", reason=reason, steps=step - 1)
    return TurnResult(
        text=f"I stopped before calling the model: {exc}",
        steps=step - 1,
        reason=reason,
        pending=_pending(gate),
    )


def _pending(gate: PolicyGate | None) -> list[PendingAction]:
    return list(gate.pending.values()) if gate is not None else []
