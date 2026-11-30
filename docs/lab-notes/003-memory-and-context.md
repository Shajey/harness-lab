# Lab note 003: Temporal memory and the context compiler

- Date: 2026-11-29
- Increment: 3
- Cost: $0 (fake provider only)
- Decision record: [0004](../decisions/0004-temporal-memory-and-context-compiler.md)

## What we built

| File | What it is |
| --- | --- |
| `src/harness/memory.py` | Append-only facts with `valid_from`; "what is true at T"; `remember` and `recall_history` tools |
| `src/harness/context.py` | The context compiler: builds each request and a manifest of what went in and why |
| `src/harness/kernel.py` | Calls the compiler before each model call and traces the manifest |
| `src/harness/trace.py` | Readable timeline lines for context and gate events |
| `apps/memory_demo.py` | Offline demo: three sessions of "The Move", showing what the model would see |
| `tests/` | 20 new tests (67 in total) |

## Where memory and context sit

```mermaid
flowchart LR
    subgraph Session 1
        U1[User: I move to NY on 15 Dec] --> K1[Kernel]
        K1 --> G1{Gate: write allowed?<br/>no untrusted content}
        G1 -->|allow| R[remember tool]
        R --> S[State boundary]
        S --> M[(memory.json<br/>append-only facts)]
    end
    subgraph Session 2, a fresh conversation
        U2[User: where is my vet visit?] --> K2[Kernel]
        K2 --> CC[Context compiler]
        M -->|facts true now + planned changes| CC
        CL[Clock] -->|current time| CC
        CC -->|request| P[Model]
        CC -->|manifest| T[(Trace)]
    end
```

## Walkthrough: four ideas to take away

1. **Memory answers "what is true at time T", not "what was written last".** `Memory.value_at` walks the facts for a key in `valid_from` order and keeps the last one that has started. Announcing the move on 1 December adds a New York fact that starts on 15 December. Until then London is still current, and New York appears under "Planned changes". After the 15th, New York is current and London is no longer shown. Nothing is ever overwritten; `history()` still returns both.
2. **The model only knows what the compiler puts in the request.** In `context.py`, `compile` builds the system prompt from sections (base, time, facts now, planned changes) and trims the conversation. In configuration C, session 2 starts with an empty conversation, and the facts arrive only through the system prompt. Run `apps/memory_demo.py` with and without `--stateless` to see the difference.
3. **The manifest is how you debug a wrong answer.** Every compile leaves a `context_compiled` event listing the sections, their sizes, which facts were included and how many turns were dropped. If the agent says "London" on 20 December, the manifest tells you which bug you have:
   - If the manifest shows New York as current, the model ignored a fact it had. That is a prompt or model problem.
   - If it doesn't, the harness never gave it the fact. That is a memory or compiler problem.
4. **Trimming must respect tool pairs.** `_window` cuts only where a user message with text starts a turn. Tool results are also user-role messages, and cutting between a tool call and its result would make the request invalid for the API. `test_window_never_splits_a_tool_call_from_its_result` guards this.

Memory writes reuse increment 2's safety. `remember` is a write tool, so after a handbook lookup in the same turn the gate refuses it (`test_injected_fact_from_a_document_is_not_saved`). Every saved fact has an intent and commit in the trace, with state hashes.

## Try it yourself

1. Run `uv run python apps/memory_demo.py`. Read the three system prompts and find where London stops being current.
2. Run it again with `--stateless`. What does the model see in session 2? Predict how configuration A will score on The Move in increment 4.
3. **Inject a fault:** in `src/harness/memory.py`, in `value_at`, replace `if datetime.fromisoformat(fact.valid_from) <= at:` with `if True:`. This turns temporal memory into "last write wins". Predict how many tests fail, then run `uv run pytest`. (We saw 4.) Run the demo and look at session 2. Restore the line.
4. **Turn a knob:** in `src/harness/context.py`, change `FULL`'s `history_turns=6` to `history_turns=1`. Which tests still pass, and why does memory make a tiny window survivable? Change it back.

## What we predicted, what we saw

Prediction: a list of facts plus a "true at T" rule handles The Move without a database or embeddings. Observed: `memory.py` is about 70 lines of logic, and the demo shows the correct city on each side of the move date.

A cost we did not fully expect: the system prompt now changes every session (time and facts), which works against prompt caching. The base prompt goes first so a cached prefix is still possible. We will measure the effect in the live runs.

## Next

Increment 4: the scenario runner and fixtures for "The Move" and "The Policy Question", graders that read the calendar and memory files rather than the model's words, written predictions, and the pass thresholds frozen before any live run.
