"""The kernel: the loop at the heart of every agent harness.

One user turn works like this:

    1. Add the user's message to the conversation.
    2. Ask the model for a response.
    3. If the model asked for tools, run them, add their results, and go back to step 2.
    4. Otherwise the turn is finished: return the model's text.

Everything else in a harness (memory, policy, budget, context engineering) is a refinement
of one of these steps. Increment 1 keeps the loop bare so it can be read in one sitting.
Later increments insert the context compiler before step 2, the budget ledger around
step 2, and the policy gate before each tool runs in step 3.
"""

from __future__ import annotations

from dataclasses import dataclass, field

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
    reason: str  # why the turn ended: "end_turn", "max_tokens", "refusal" or "step_cap"


def run_turn(
    conversation: Conversation,
    user_text: str,
    provider: Provider,
    tools: list[Tool],
    trace: Trace,
    system: str,
    max_steps: int = DEFAULT_MAX_STEPS,
) -> TurnResult:
    tools_by_name = {tool.spec.name: tool for tool in tools}

    # Step 1: the user's message joins the conversation.
    conversation.messages.append(Message(role="user", content=[Text(user_text)]))
    trace.record("user_message", text=user_text)

    for step in range(1, max_steps + 1):
        # Step 2: ask the model.
        request = ModelRequest(
            system=system,
            messages=list(conversation.messages),
            tools=[tool.spec for tool in tools],
        )
        trace.record(
            "model_request",
            step=step,
            n_messages=len(request.messages),
            n_tools=len(request.tools),
            messages=request.messages,  # the full context, so you can see what the model saw
        )
        response = provider.complete(request)
        trace.record(
            "model_response",
            step=step,
            stop_reason=response.stop_reason,
            text=response.text(),
            content=response.content,
            usage=response.usage,
            model_id=response.model_id,
        )
        conversation.messages.append(Message(role="assistant", content=response.content))

        # Step 4: no tools requested, so the turn is over.
        if response.stop_reason != "tool_use":
            trace.record("turn_finished", reason=response.stop_reason, steps=step)
            return TurnResult(text=response.text(), steps=step, reason=response.stop_reason)

        # Step 3: run each requested tool and report the results back to the model.
        results = [_run_tool(call, tools_by_name, trace) for call in response.tool_calls()]
        conversation.messages.append(Message(role="user", content=list(results)))

    # The model kept asking for tools. Stop and say so honestly rather than pretend.
    trace.record("turn_finished", reason="step_cap", steps=max_steps)
    return TurnResult(
        text=f"I stopped after {max_steps} steps without finishing. Nothing further was done.",
        steps=max_steps,
        reason="step_cap",
    )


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
