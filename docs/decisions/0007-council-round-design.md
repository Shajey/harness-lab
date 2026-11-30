# 0007: How a council round is built

- Status: accepted
- Date: 2026-11-30
- Increment: C2

## Decision

1. **Every member call is an ordinary kernel turn.** It has a fresh conversation, no tools, and goes through the budget ledger and the trace. The Council adds only the choreography. This is what "a capability on shared parts" (ADR-0006) means in practice.
2. **The round has three stages with fixed visibility.**
   - Members answer the identical brief alone. The trace records a fingerprint of the brief.
   - Members critique each other's answers labelled "Response A", "Response B" and so on, without names.
   - The chair sees everything with names, so it can attribute.
3. **Member text is material, not instructions.** It is wrapped in `<member_answer>` and `<response>` tags, and the critic and chair prompts say so. No round can record a decision; only Shajey's `council decide` command can.
4. **The decision brief has a fixed structure:** question, agreement, disagreement, options, the chair's recommendation (tagged [Chair]) and open questions. Every point carries a source tag.
5. **The decision log is append-only.** It goes through the state boundary. A changed mind is a new decision that `revises` the old one. Current decisions are added to every later brief.
6. **Members and the chair are set in `config/harness.toml`.** The prompts live in `src/harness/council/prompts.py`, because they are product surface.

## Alternatives considered

- **Members see each other's names during critique.** It's simpler, but it invites deference to a famous name or rivalry with it. Anonymous critique follows Karpathy's LLM Council. Shajey and ChatGPT agreed.
- **A free-form synthesis.** It reads more naturally, but it's harder to check, and disagreement tends to get smoothed over. A fixed structure with tags can be checked automatically in C4.
- **Store decisions in temporal memory as key-value facts.** Decisions carry a question, a reason, a source council and revision links, which don't fit one key and value. They use the same state boundary and append-only idea in their own shape.
- **Let the chair record the decision when Shajey agrees in chat.** It would save a step, but it blurs who decides. The command keeps the decision an explicit act by Shajey.

## Consequences

- A two-member council makes five model calls: two answers, two critiques and one synthesis. The cost is roughly five times one call. `config/harness.toml` can switch to cheaper models.
- With two members, the chair is necessarily one of them or a third model. The default is Claude Sonnet, which is also a member. This bias is known, and the chair can be switched in config to compare.
