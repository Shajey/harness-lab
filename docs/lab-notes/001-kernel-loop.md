# Lab note 001: The kernel loop

- Date: 2026-11-29
- Increment: 1
- Cost: $0 (fake provider only)

## What we built

| File | What it is | Lines of logic |
| --- | --- | --- |
| `src/harness/kernel.py` | The loop: user message, model call, tools, repeat | about 60 |
| `src/harness/providers/base.py` | The harness's own message format (the seam that makes models swappable) | about 50 |
| `src/harness/providers/fake.py` | A scripted "model" that costs nothing | about 40 |
| `src/harness/trace.py` | Append-only JSON Lines record of every event, plus a timeline viewer | about 60 |
| `src/harness/clock.py` | A real clock and a fixed clock for tests | about 20 |
| `src/harness/tools/__init__.py` | The `Tool` type and one harmless tool | about 20 |
| `apps/cli.py` | Offline terminal chat | about 40 |
| `tests/test_kernel.py` | 9 tests of the loop and trace | |

## How one turn flows

```mermaid
sequenceDiagram
    participant U as User (CLI)
    participant K as Kernel
    participant P as Provider (fake today)
    participant T as Tool
    participant TR as Trace
    U->>K: "What time is it?"
    K->>TR: user_message
    K->>P: ModelRequest (system, messages, tool specs)
    K->>TR: model_request
    P-->>K: ModelResponse (stop_reason = tool_use, ToolCall)
    K->>TR: model_response
    K->>T: run get_current_time
    K->>TR: tool_call, tool_result
    K->>P: ModelRequest (now includes the ToolResult)
    P-->>K: ModelResponse (stop_reason = end_turn, text)
    K->>TR: model_response, turn_finished
    K-->>U: "The time is ..."
```

## Walkthrough: three ideas to take away

1. **The model never acts; it only asks.** A response with `stop_reason = "tool_use"` contains `ToolCall` blocks. The kernel decides whether and how to run them (`_run_tool`). In increment 2, the policy gate sits exactly there.
2. **Tool results go back as a user-role message.** The model sees them on the next call as part of the conversation. That is why the second request in the trace has 5 messages instead of 3: user, assistant (tool call), user (tool result).
3. **Failures are information, not crashes.** An unknown tool or a tool that raises an exception becomes a `ToolResult` with `is_error = True`. The model reads it and can explain or retry. The step cap stops a model that keeps calling tools, and the kernel then says honestly that it stopped.

The kernel only ever appends to `Conversation.messages`. It never edits history. That matters later for prompt caching (a stable prefix is cheaper) and for honest traces.

## Try it yourself

1. `uv run python apps/cli.py`, type `hello`, then `what time is it?`, then `quit`.
2. Print the trace with the command it shows you. Find the line where the tool result goes back to the model.
3. **Inject a fault:** in `apps/cli.py`, change `"get_current_time"` in `offline_responder` to `"get_the_time"` (a tool that does not exist). Run the chat again, ask the time, and read the trace. You should see `tool result ERROR: No tool named 'get_the_time' exists.` and the harness keeps running. Change it back.
4. **Hit the step cap:** in `tests/test_kernel.py`, look at `test_step_cap_stops_a_looping_model_and_says_so`. Change `max_steps=3` to `max_steps=5` and predict how many requests the provider receives before running `uv run pytest -k step_cap`.

## What we predicted, what we saw

Prediction: the loop needs no more than about 60 lines once tools, tracing and the step cap are included. Observed: `run_turn` and `_run_tool` together are about 60 lines of logic. The trace for a two-turn chat is 12 events, which is readable by eye; it will grow quickly once memory and context are added, so the timeline view will matter.

## Next

Increment 2: real tools for the scenarios (mock calendar, handbook lookup), the state boundary for safe writes, the policy gate with action-bound confirmation, and the budget ledger.
