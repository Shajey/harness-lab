# 0006: The Council is the first product, built as a capability on shared harness parts

- Status: accepted (Shajey, with ChatGPT's review, 30 November 2026)
- Date: 2026-11-30
- Supersedes: the product framing of charter v0.3 (not ADRs 0001 to 0005)

## Context

Charter v0.3 framed the harness as a personal assistant, tested on synthetic scenarios ("The Move", "The Policy Question"), with "the Lab itself" as the first real use case after Milestone 1. Claude read that as an assistant that helps run the Lab. Shajey meant something different: a harness that runs the collaboration between Shajey, ChatGPT and Claude, replacing the manual relay of documents between them. The gap was found after increment 4, when Shajey asked what the harness's use cases were.

Shajey also clarified their role: product manager and architect, learning harness engineering through design and observed behaviour, not by learning Python.

## Decision

1. **The first product is the Council**, described in [Product Brief v0.4](https://docs.google.com/document/d/1_dfPDyhBO1m5KNa-Ez3BAoOetvj3fiErDLzSaL8zyfY/edit). Shajey asks once. Members answer independently and critique each other anonymously. A configurable chair writes an attributed synthesis that keeps disagreements. Shajey decides, and the decision is remembered.
2. **The Council is a capability on shared parts, not a rewrite** (ChatGPT's main recommendation). It uses the existing kernel loop, provider adapters, budget ledger, temporal memory, context compiler, gate and trace. Council-specific code lives in its own package.
3. **API members first.** The MCP council hub (apps joining as connectors) and agent-CLI members come later, behind the same member interface.
4. **Working rules change** (`CLAUDE.md`). Explanations and lab notes are at architecture level, and experiments are run from the command line. The "synthetic data only" rule becomes "no secrets or other people's personal data in council briefs", because the product now handles Shajey's real questions.
5. **Increments 0 to 4 are kept.** The Move and The Policy Question remain as regression tests for the shared parts. The scenario runner and graders will also test the Council.

## Alternatives considered

- **Finish Milestone 1 as planned, then build the Council.** That would mean live runs and budget spent on scenarios that don't measure the product Shajey wants. Rejected.
- **Restart with a Council-specific design.** That would throw away tested parts that the Council needs anyway: budget across providers, decision memory, trace and untrusted-content handling. Rejected.
- **Start with the MCP hub, so members are the real apps.** It keeps each app's own context, but every round needs Shajey to prompt each app. That is less automation for the first version, and harder to test. Deferred to increment C6.
- **Use an existing multi-agent framework.** It's quicker to demo, but it hides the mechanisms this lab exists to understand. Rejected, as in ADR-0001.

## Consequences

- The harness now sends real content to two external providers, so two API keys are needed and the budget covers both.
- Evaluation changes from "pass rates on synthetic scenarios" to "brief quality rated by Shajey, plus automatic provenance and disagreement checks".
- Earlier lab notes stay as they are. They describe the parts the Council is built on.
