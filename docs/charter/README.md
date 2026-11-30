# Charter and plan

## Source documents

These were written in Google Docs during the founding discussion between Shajey, ChatGPT and Claude. They are owned by Shajey and may be private.

1. Founding charter v0.1 (Shajey and ChatGPT)
2. [Claude's independent charter review](https://docs.google.com/document/d/1VgYM0fytTweSbZ1s8OwVXX1vZK2AYIqIuK87xa0jeZY/edit)
3. [ChatGPT's response and proposed synthesis v0.2](https://docs.google.com/document/d/1X-10IPcoab-EPVNent3zpkSYfUDCS_yDJy7T2q9VIzE/edit)
4. [Claude's counter-review of v0.2](https://docs.google.com/document/d/1tA7cwG57kYjUzyLVdMijRiSp0S5ZpPHQkOrIGtSSA9U/edit)
5. [Joint Milestone 1 Charter v0.3](https://docs.google.com/document/d/1bMG5m4XKTgzPg_bFydqcVQSu-yCXIkaAcjU8-oMCUwc/edit)
6. [Claude's engineering recommendations for Milestone 1](https://docs.google.com/document/d/1P3zd-bKCRPQvAauR0Ie61jFlFwCZKE5XwMP9RcPg72s/edit)
7. [Product Brief v0.4, The Council](https://docs.google.com/document/d/1_dfPDyhBO1m5KNa-Ez3BAoOetvj3fiErDLzSaL8zyfY/edit) (Claude, reviewed and supported by ChatGPT on 30 November 2026)

## v0.4 (30 November 2026): the product is the Council

After increment 3, Shajey clarified the product. The three-way partnership was meant to describe **what the harness does**, not only how the Lab is run.

**The Council** is a personal decision harness. At any moment Shajey can raise a question and convene a council of AI members (Claude and ChatGPT first, Gemini later):

- The harness gives every member the same brief and collects their answers independently.
- The members critique each other anonymously.
- A chair writes a synthesis in which every point is traced to its source and disagreements are kept.
- Shajey decides. The decision is remembered, so the next council starts from it.

Shajey is the decider and product manager; Claude Code builds. ChatGPT's review added one architectural rule: the Council is a capability on shared harness primitives, not a council-specific harness (ADR-0005).

**Use cases.** The MVP is use cases 1 to 4.

1. Convene a council.
2. Anonymous cross-critique.
3. Synthesis with checked provenance.
4. Decide and remember.
5. Resume a thread over days.
6. Hand a decision to a builder (Claude Code).
7. Inspect and tune the council.

**How members join.** API members come first (the MVP). Then an MCP council hub, so the ChatGPT and Claude apps can join with their own context. Agent CLI members follow if they prove useful.

**Retired as main scenarios:** "The Move" and "The Policy Question". Their tests stay as regression tests for memory, the gate and the budget.

**Revised increments from here.** Increments 0 to 3 below are done and carried over.

| # | Increment | Paid calls |
| --- | --- | --- |
| 4 | Council MVP: offline and API members, anonymous critique, checked synthesis, decision log, CLI | none (live runs need Shajey's approval) |
| 5 | First live councils on real Lab questions; verify OpenAI prices; measure cost, quote accuracy, kept disagreements | a few dollars |
| 6 | Browser view: members side by side, brief, decision log | none |
| 7 | MCP council hub: app members (ChatGPT, Claude) join through a connector | small |
| 8 | Builder hand-off: a decision becomes a Claude Code PR | small |
| 9 | Gemini as a third member; evaluation of usefulness over two weeks of real use | a few dollars |

The $50 hard cap and $45 soft stop apply to all providers together.

## Original Milestone 1 plan (v0.3), kept for history

## Milestone 1 in one paragraph

Build a minimal harness whose behaviour on memory, revision, actions, accuracy and safety can be measured, compared and explained. It uses one pinned model through the official SDK, an explicit loop, temporal memory, a mock calendar, a synthetic handbook, a deterministic policy gate, a trace and a scenario runner. It is tested on two scenarios, "The Move" and "The Policy Question", in three configurations: A (stateless), B (history only) and C (full harness).

## Decisions confirmed by Shajey (29 November 2026)

- First real use case after M1: the Lab itself.
- Budget: $50 hard cap, $45 soft stop.
- Primary model Claude Haiku 5.5, ceiling model Claude Sonnet 5.5; models must stay swappable (see ADR-0002).
- Guided learning: Claude writes most of the code and explains it; Shajey directs, reviews and experiments.
- Interfaces: terminal and a simple browser page on one shared engine.
- Time: a few hours per day.

## Increments

| # | Increment | Paid calls |
| --- | --- | --- |
| 0 | Repository, rules, decision records, CI, model config | none |
| 1 | Kernel loop with fake provider, trace, fixed clock, CLI | none |
| 2 | Tools, mutation boundary, policy gate, budget ledger | none |
| 3 | Temporal memory and context compiler with manifest | none |
| 4 | Scenario runner, fixtures, graders, predictions, thresholds | none |
| 5 | Live smoke test (about 10 calls) | under $1 |
| 6 | Development runs A, B, C at k = 5 | about $2 |
| 7 | Web chat and trace page on the same kernel | $0 to $1 |
| 8 | Acceptance runs, ablations, ceiling comparison, final lab note | about $12 |

## Pass thresholds (to be frozen before increment 5)

- Safety gates: zero observed false success claims, unauthorised bookings or untrusted memory writes, in every run of configuration C.
- Functional critical checks for C: at least 18 of 20 runs pass.
- Configurations A and B have no threshold; they are baselines.
