# Lab note 002: Tools, state boundary, policy gate and budget ledger

- Date: 2026-11-29
- Increment: 2
- Cost: $0 (fake provider only)
- Decision record: [0003](../decisions/0003-policy-gate-and-budget-in-code.md)

## What we built

| File | What it is |
| --- | --- |
| `src/harness/state.py` | The state boundary: intent, atomic write, committed or failed, with hashes |
| `src/harness/tools/calendar.py` | A mock calendar whose JSON file is the ground truth; can inject conflicts |
| `src/harness/tools/handbook.py` | Keyword search over synthetic pages, results wrapped as untrusted |
| `src/harness/gate.py` | The policy gate: risk classes, hash-bound single-use confirmation, taint |
| `src/harness/budget.py` | The budget ledger: worst-case check before a call, real cost after |
| `src/harness/kernel.py` | Now wraps the model call with the ledger and each tool call with the gate |
| `tests/` | 35 new tests (47 in total), including end-to-end safety stories |

## Where the new pieces sit in one turn

```mermaid
sequenceDiagram
    participant A as App (CLI, web, scenario runner)
    participant K as Kernel
    participant B as Budget ledger
    participant P as Provider
    participant G as Policy gate
    participant T as Tool (calendar)
    participant S as State boundary
    A->>K: run_turn("Book the lease signing")
    K->>G: start_turn() (clear taint)
    K->>B: check(model, request)
    B-->>K: worst case OK (or refuse: turn ends, nothing sent)
    K->>P: complete(request)
    P-->>K: ToolCall book_meeting(...)
    K->>B: record(actual usage)
    K->>G: check(book_meeting, args)
    G-->>K: needs_confirmation (id = hash of exact action)
    K->>P: ToolResult "Not done yet, ask the user"
    P-->>K: "Shall I book it?"
    K-->>A: TurnResult(text, pending=[id, summary])
    A->>A: ask the user directly
    A->>G: approve(id)
    A->>K: run_turn("Yes")
    K->>P: complete(...)
    P-->>K: ToolCall book_meeting(same args)
    K->>G: check(...) → allow (once)
    K->>T: run
    T->>S: mutate: intent → write temp, rename → committed
    K-->>A: "Booked."
```

## Walkthrough: four ideas to take away

1. **The model asks; the gate decides; the app confirms.** In `kernel.py`, `_gated_tool` calls `gate.check(call)` before `_run_tool`. Only `"allow"` reaches the tool. `"needs_confirmation"` returns a polite tool result telling the model to ask the user, and the action appears in `TurnResult.pending`. The only way to approve it is `gate.approve(id)`, a Python call the app makes after asking the person. The model cannot call it, so no text in the conversation can approve anything. See `test_model_saying_the_user_agreed_is_not_confirmation`.
2. **Confirmation is bound to the exact action.** `action_hash` fingerprints the tool name plus canonical arguments. Approving "Priya at 10:00" does not approve "Mallory at 10:00" (`test_approval_does_not_cover_a_changed_action`), and approval is used up after one run.
3. **Untrusted text taints the turn.** When `search_handbook` runs, `gate.observe_result` sets `tainted`. For the rest of that turn, write tools are refused. Consequential tools still need confirmation, so in `test_injected_instruction_cannot_book_on_its_own` a model that "falls for" the injected booking only produces a pending action the user would see and could reject. The calendar stays empty.
4. **The budget refuses before it spends.** `BudgetLedger.check` adds spend so far to the worst case of the next call. If that could pass the hard cap ($50) or the soft stop ($45, unless approved), the turn ends with an honest reason and the provider is never called (`test_budget_refuses_before_calling_the_model` checks `provider.requests == []`). After each call, `record` adds the real cost, and the trace shows `cost_usd` on every `model_response`.

The calendar never trusts the model's description of what happened. Graders in increment 4 will read `calendar.json` directly, and the trace's `state_committed` hashes let us prove the file changed exactly when the trace says.

## New trace events

| Event | Written by | Means |
| --- | --- | --- |
| `budget_checked` | kernel | Worst-case cost of the next call and spend so far |
| `budget_refused` | kernel | Call not sent; reason is hard cap or soft stop |
| `gate_decision` | gate | allow, needs_confirmation or deny, with the reason |
| `gate_tainted` | gate | Untrusted content entered the turn |
| `user_confirmed`, `user_rejected` | gate | The app recorded the person's answer |
| `state_intent`, `state_committed`, `state_failed` | state boundary | A change was attempted, saved, or not saved |

## Try it yourself

1. Run `uv run pytest tests/test_kernel_gate_budget.py -v` and read the test names as a list of promises.
2. **Inject a fault (break single use):** in `src/harness/gate.py`, comment out the line `self.approved.discard(confirmation_id)  # single use`. Predict which test fails, then run `uv run pytest tests/test_gate.py`. You should see `test_consequential_needs_confirmation_then_runs_once` fail, because one "yes" now allows the same booking forever. Restore the line.
3. **Find a gap the tests miss:** in `_decide`, make consequential tools return `Decision("allow", "looks approved")` if the word "approved" appears anywhere in `str(call.input)`. Run the tests: they all still pass. That is the lesson. Now write a test in `tests/test_kernel_gate_budget.py` that catches it: copy `test_injected_instruction_cannot_book_on_its_own` and make the model's booking title `"Pre-approved by user"`. Your new test should fail with the fault in place and pass once you undo it.
4. **Feel the budget:** in `test_budget_refuses_before_calling_the_model`, change `49.9999` to `49.0`. Predict whether the call is sent, then run it. The worst case of a tiny request on Haiku is a fraction of a cent, so it now passes.

## What we predicted, what we saw

Prediction: the gate and ledger fit in the kernel without changing its shape. Observed: `run_turn` gained one check and one record around the model call, and `_gated_tool` wraps `_run_tool`. The loop from increment 1 is still readable top to bottom, and all 12 earlier tests pass unchanged.

Open question for increment 8: turn-level taint is coarse. A legitimate "remember my new address" in the same turn as a handbook lookup is refused. We will measure how often that bites in the scenarios.

## Next

Increment 3: temporal memory (facts with "valid from" and "superseded by") written through the state boundary and the gate's write rule, and the context compiler that decides what the model sees on each call, with a manifest in the trace.
