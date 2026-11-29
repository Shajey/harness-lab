"""Terminal chat, offline.

Until the live provider exists (increment 5), the "model" here is a tiny rule-based
responder so you can watch the loop and the trace work without spending anything:
ask it what time it is and it will call the get_current_time tool.

Run:   uv run python apps/cli.py
Then:  uv run python -m harness.trace runs/<run_id>/trace.jsonl
"""

from __future__ import annotations

from harness.clock import SystemClock
from harness.kernel import Conversation, run_turn
from harness.providers.base import ModelRequest, ModelResponse, ToolResult
from harness.providers.fake import ResponderProvider, call_tool, say
from harness.tools import current_time_tool
from harness.trace import Trace

SYSTEM = "You are a helpful assistant in the Agent Harness Lab."


def offline_responder(request: ModelRequest) -> ModelResponse:
    """Pretend to be a model: call the clock tool for time questions, otherwise echo."""
    last = request.messages[-1]
    tool_results = [b for b in last.content if isinstance(b, ToolResult)]
    if tool_results:
        return say(f"(offline) The time is {tool_results[0].content}.")
    user_text = last.content[0].text
    if "time" in user_text.lower():
        return call_tool("get_current_time", {}, preamble="Let me check the clock.")
    return say(f"(offline) You said: {user_text}")


def main() -> None:
    clock = SystemClock()
    trace = Trace(clock)
    provider = ResponderProvider(offline_responder)
    tools = [current_time_tool(clock)]
    conversation = Conversation()

    print(f"Offline chat. Trace: {trace.path}. Type 'quit' to stop.")
    while True:
        try:
            user_text = input("you> ").strip()
        except EOFError:
            break
        if user_text.lower() in {"quit", "exit"}:
            break
        if not user_text:
            continue
        result = run_turn(conversation, user_text, provider, tools, trace, SYSTEM)
        print(f"bot> {result.text}")
    print(f"\nRead the trace with:  uv run python -m harness.trace {trace.path}")


if __name__ == "__main__":
    main()
