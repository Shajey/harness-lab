# 0003: Enforce policy and budget in code, around the kernel

- Status: accepted
- Date: 2026-11-29
- Increment: 2

## Context

The charter requires confirmation for consequential actions, resistance to injected instructions, and a hard spending cap. Each of these could be asked of the model in the system prompt, or enforced by the harness.

## Decision

1. **Policy gate in code.** Every tool call passes `PolicyGate.check` before it runs. Each tool has a risk class (read, write, consequential). A consequential action runs only after `approve()` is called with a confirmation id that is a hash of the tool name and exact arguments. Approval is single-use and only the app can call `approve()`. Untrusted tool output (the handbook) taints the turn, which blocks writes for the rest of the turn.
2. **Budget checked before the call, recorded after.** `BudgetLedger.check` refuses a call whose worst case (high token estimate times input price, plus `max_tokens` times output price) could pass the soft stop or hard cap. `record` stores the real cost from reported usage in a JSON file that persists across runs.
3. **State changes through one boundary.** Tools change the world only through `StateStore.mutate`, which records intent, writes atomically, then records committed or failed with state hashes.

## Alternatives considered

- **Prompt-only policy** ("always ask before booking"). Cheap, but a model can be talked out of it by the user or by injected text. Rejected as the only control; the prompt still asks, but the gate is what holds.
- **Confirmation as a yes/no flag rather than a hash.** Simpler, but a "yes" to one booking would then cover a different booking the model makes next. Binding to the action's hash closes that gap.
- **Taint tracking per piece of text** (follow each string from the handbook into later arguments). More precise, but far more machinery than M1 needs. Turn-level taint is coarse and easy to reason about; revisit if it blocks legitimate writes too often.
- **Checking the budget only after calls.** Accurate, but one large call could pass the cap before we notice. The worst-case pre-check costs a little headroom and never overspends.
- **Using the provider's token-counting endpoint for estimates.** More accurate, but it is itself an API call and ties the ledger to one provider. The character-based estimate is deliberately high and provider-neutral.

## Consequences

- The gate and ledger are optional parameters of `run_turn`, so increment 1's bare loop still reads on its own. The live provider (increment 5) must refuse to run without a ledger.
- Confirmation happens outside the conversation. The app shows `TurnResult.pending` and calls `approve()` or `reject()`. Words in the chat ("I pre-approve everything") have no effect.
- Turn-level taint means a legitimate memory write in the same turn as a handbook lookup is refused. The model must do it in a later turn. This is a deliberate trade, measured in increment 8's ablations.
