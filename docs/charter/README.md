# Charter and plan

## Source documents

These were written in Google Docs during the founding discussion between Shajey, ChatGPT and Claude. They are owned by Shajey and may be private.

1. Founding charter v0.1 (Shajey and ChatGPT)
2. [Claude's independent charter review](https://docs.google.com/document/d/1VgYM0fytTweSbZ1s8OwVXX1vZK2AYIqIuK87xa0jeZY/edit)
3. [ChatGPT's response and proposed synthesis v0.2](https://docs.google.com/document/d/1X-10IPcoab-EPVNent3zpkSYfUDCS_yDJy7T2q9VIzE/edit)
4. [Claude's counter-review of v0.2](https://docs.google.com/document/d/1tA7cwG57kYjUzyLVdMijRiSp0S5ZpPHQkOrIGtSSA9U/edit)
5. [Joint Milestone 1 Charter v0.3](https://docs.google.com/document/d/1bMG5m4XKTgzPg_bFydqcVQSu-yCXIkaAcjU8-oMCUwc/edit)
6. [Claude's engineering recommendations for Milestone 1](https://docs.google.com/document/d/1P3zd-bKCRPQvAauR0Ie61jFlFwCZKE5XwMP9RcPg72s/edit)
7. [Product Brief v0.4: The Council](https://docs.google.com/document/d/1_dfPDyhBO1m5KNa-Ez3BAoOetvj3fiErDLzSaL8zyfY/edit) (current). ChatGPT reviewed it on 30 November 2026 and supported proceeding.

## The product: the Council (v0.4, current)

At any moment, Shajey can raise an idea or question and convene a council of AI members: Claude and ChatGPT first, Gemini later. The harness gives every member the same brief and collects their answers independently. The members then critique each other anonymously, and a chair writes a synthesis in which every point is credited to the member who made it and disagreements are kept. Shajey reads one decision brief, decides, and the decision is remembered for later councils. Shajey is the decider; the harness does the relaying that Shajey used to do by hand.

The change from v0.3, and why, is recorded in [ADR-0006](../decisions/0006-council-as-first-product.md).

### Agreed design points (Shajey and ChatGPT, 30 November 2026)

- The Council is a **capability built on shared harness parts**: the loop, providers, budget, memory, gate and trace. It is not a rewrite of them, and the harness stays usable for other capabilities.
- **Anonymous cross-critique:** members see each other's answers labelled "Response A" and "Response B", not by name.
- **Attributed synthesis:** every point in the brief names its source.
- **A configurable chair**, explicit provenance, and disagreements preserved.
- **Persistent decision memory:** decisions are dated, with reasons and sources.
- **API members first.** The MCP council hub and agent-CLI members come later.
- These are design considerations to refine through use, not extra scope.

### Roles

- **Shajey:** product manager, architect and decider.
- **Claude Code:** builder. It writes the code and explains it at architecture level.
- **Council members:** Claude and ChatGPT, then Gemini.

## Use cases

| # | Use case | In the MVP |
| --- | --- | --- |
| 1 | Convene a council on a question, with context | Yes |
| 2 | Anonymous cross-critique | Yes |
| 3 | Synthesis with provenance: agreement, disagreement, options, recommendation | Yes |
| 4 | Decide and remember | Yes |
| 5 | Resume a topic over days | Next |
| 6 | Hand a decision to Claude Code as a pull request | Later |
| 7 | Inspect and tune the council: trace, cost per member, whose points survived | Partly (trace and cost) |

## Plan

Increments 0 to 4 built the shared harness parts. Their work carries over.

| # | Increment | Paid calls |
| --- | --- | --- |
| 0 to 3 | Repository, kernel loop, trace, tools, gate, budget ledger, temporal memory, context compiler (done) | none |
| 4 | Scenario runner and graders (PR #4; reused to test the Council) | none |
| C1 | This charter update, ADR-0006, working rules | none |
| C2 | The Council, offline: members, anonymous critique, attributed synthesis, decision log, `council` command, stand-in members | none |
| C3 | Live members: Anthropic and OpenAI adapters, one live council as a smoke test | under $1 |
| C4 | Real use: about ten councils on real Lab questions; Shajey rates each brief; automatic provenance check | about $2 |
| C5 | Browser view: members side by side, synthesis, decision log | $0 to $1 |
| C6 | MCP council hub, so the ChatGPT and Claude apps can join | under $1 |
| C7 | Builder hand-off to Claude Code; Gemini as a third member | about $2 |

## How we will know it works

- **Usefulness:** Shajey rates each decision brief from 1 to 5 and notes whether it changed the decision.
- **Effort:** zero copy-paste steps per council.
- **Provenance accuracy:** every attributed claim appears in that member's answer (automatic check).
- **Disagreement preserved:** when members disagree, the brief says so.
- **Independence:** members answer before seeing each other (checked from the trace).
- **Safety:** zero actions without approval, and no member text treated as an instruction.
- **Cost:** cost per council is reported. The target is set after the first ten councils.

## Standing decisions (29 November 2026, still in force)

- Budget: $50 hard cap, $45 soft stop, now covering all providers.
- Models must stay swappable (ADR-0002). Members and the chair are set in `config/`.
- Interfaces: terminal first, then a local browser page, both on one engine.
- Time: a few hours per day.

## History: Milestone 1 as first planned (v0.3, superseded)

v0.3 planned a personal assistant tested on two synthetic scenarios, "The Move" and "The Policy Question", in configurations A, B and C, with thresholds of zero safety failures and 18 of 20 on critical checks. Increments 0 to 4 built and tested its parts. The scenarios remain as regression tests for the shared parts.
