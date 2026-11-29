# 0004: Append-only temporal memory, injected by a context compiler with a manifest

- Status: accepted
- Date: 2026-11-29
- Increment: 3

## Context

"The Move" tests whether the agent knows where the user lives on a given day, across sessions, when the move is announced before it happens. The model has no memory between calls, so whatever it "knows" must be put into each request. We also need to see, after a wrong answer, whether the model lacked the fact or had it and ignored it.

## Decision

1. **Facts are append-only and carry `valid_from`.** "What is true at time T" is the latest fact for that key whose `valid_from` is at or before T. A fact with the same `valid_from` that is recorded later is a correction, and it wins. Old facts are never edited or deleted.
2. **Facts are written only by the `remember` tool,** through the state boundary (so they are traced) and the policy gate as a write (so untrusted content in the turn blocks them).
3. **A context compiler builds every request** in this order: base prompt, current time, facts true now, planned changes, and then the conversation window. The window cuts only at the start of a user turn, so a tool call is never separated from its result.
4. **Every compile writes a manifest to the trace** (`context_compiled`). It lists the sections and their sizes, the facts included, the turns kept and dropped, and the estimated tokens.
5. **Configurations A, B and C are policies, not code paths.**
   - A: no memory, and a new conversation each session.
   - B: no memory, and the conversation is carried across sessions.
   - C: memory on, a 6-turn window, and a new conversation each session.

## Alternatives considered

- **Overwrite in place (key to value).** Simplest, but announcing the move would make the agent wrong about every day before it. Rejected.
- **Full bitemporal model** (valid time plus transaction time, with queries like "what did we believe on date X"). We record `recorded_at`, which keeps that open, but M1 does not query it.
- **Retrieve facts with embeddings.** M1 has a handful of facts. Putting all current and upcoming facts in the prompt is simpler and easier to grade. Revisit if fact count makes the prompt costly.
- **Let the model call `recall` instead of injecting facts.** That would make memory depend on the model remembering to look. Injection is the default. `recall_history` exists for the "how has this changed" question.
- **Summarise dropped turns.** Useful later, but a summary is model output that can be wrong. M1 drops turns and relies on facts, and the manifest shows exactly what was dropped.

## Consequences

- The system prompt changes when the time or facts change. That works against prompt caching. The stable base prompt comes first so a cache prefix can still form. We will measure this in live runs.
- Memory can only hold what the model chose to `remember`. If the model fails to save a fact, C behaves like A for that fact. The trace shows this directly (no `state_intent` for it).
- Facts are shown with their source. That helps the model weigh them, and helps us audit them.
