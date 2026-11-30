# 0005: The Council is a capability built on shared harness primitives

- Status: accepted
- Date: 2026-11-30
- Increment: 4
- Inputs: Product Brief v0.4 (Shajey and Claude), ChatGPT's review of it

## Context

After increment 3, Shajey clarified the product. The harness should run a council of AI models on any idea: send one brief to Claude and ChatGPT, collect independent answers and critiques, have a chair write a synthesis that shows where each point came from, and leave the decision to Shajey. Today Shajey does that relay by hand between apps and Google Docs.

ChatGPT reviewed the brief and supported it, with one main architectural recommendation: keep the Council as a capability on shared harness primitives, rather than making the whole harness council-specific. It also endorsed anonymous cross-critique, attributed synthesis, a configurable chair, explicit provenance, preserved disagreements, persistent decision memory and API members first.

## Decision

1. **The Council lives in its own package, `src/harness/council/`, and uses the shared primitives:**
   - provider adapters, through the provider-neutral message format;
   - the budget ledger and trace, through one shared function, `calls.call_model`;
   - the state boundary, for the decision log;
   - the model catalogue and a new `config/council.toml`.

   No council code knows any provider's API, and the kernel loop is untouched.
2. **A round has three phases, in a fixed order.** Members answer alone, then each critiques the others, then the chair synthesises. All answers are complete before any critique starts, which the trace shows.
3. **Critique and synthesis are anonymous; the brief Shajey reads is attributed.** Models see "Member A" and "Member B", shuffled per council. The harness holds the mapping from letter to name and applies it afterwards, including inside the chair's prose. A model cannot favour itself or a brand it cannot see.
4. **Provenance is checked in code.** The chair must quote each member it cites. The harness checks every quote word for word against that member's own answer and critique, and marks any quote it cannot find as `[NOT FOUND]`. Letters that match no member are reported. The chair's own points go in a separate section, so they are never presented as a member's view.
5. **Disagreements have their own section** in the chair's output and in the brief.
6. **The chair is configurable** (`chair` in `config/council.toml`). The default is Claude Sonnet 5.5. Anonymity reduces, but does not remove, the risk that a Claude chair favours Claude's style.
7. **Only Shajey records decisions.** Council models have no tools, so no model text can cause an action. Member text is wrapped in `<member_response>` tags and described to the chair as data. The decision log is written only by the app, after Shajey chooses an option or writes their own decision.
8. **The decision log is append-only and temporal, on the state boundary.** Each entry has a topic, the decision, the reason, the date, the council id, the question and the sources. A revision adds a new entry, and history is kept. Every brief carries the current decision for each topic (the 20 most recent), so members start from what is settled.
9. **API members first.** We add `providers/anthropic_api.py` and `providers/openai_api.py`. Both are text-only for now and refuse tool requests instead of silently dropping them. The two official SDKs (`anthropic`, `openai`) become the only model dependencies.
10. **Live councils are guarded:**
    - Offline is the default.
    - `--live` shows the worst-case cost and asks before sending.
    - A round that could cross a budget line never starts.
    - A model whose prices are not verified (`prices_verified = false`) cannot be used live.
    - Sonnet 5.5 requests use the API's server-side fallback on safety refusals.

## Alternatives considered

- **Build the council into the kernel loop as tools** (for example an `ask_member` tool). That would make the orchestration depend on a model choosing to call tools, and would hide the phase order inside model behaviour. A fixed workflow in code is simpler to inspect and to test. Rejected for the MVP.
- **Attributed critique** (members see names). Simpler, but it invites brand loyalty and self-preference. Rejected, as ChatGPT also recommended.
- **The chair sees names.** Simpler, but a Claude chair would know which answer was Claude's. Letters cost nothing, so we use them.
- **Trust the chair's attribution.** That is cheaper, but attribution is the product's main promise, so it is checked in code instead.
- **Store decisions as temporal-memory facts.** Facts carry only key, value and source. Decisions need a reason, sources and a council id, so they get their own small log on the same state boundary, with the same append-only rule.
- **MCP council hub, or agent CLIs, as members.** These are kept for later increments. API members are the most automatic and the easiest to test and trace.
- **Run members in parallel.** Faster, but sequential calls keep the trace simple to read. Parallel calls can come later without changing the phase order.

## Consequences

- One council round costs 2N + 1 model calls (5 with two members and critique on). The CLI shows the worst case before every live run.
- The kernel still has its own copy of the budget-and-trace steps. Moving it onto `call_model` is a small follow-up.
- OpenAI prices in `config/models.toml` are marked unverified until someone checks the pricing page. Live councils refuse to run until then.
- Quote checking is exact-match after normalising case, spacing and quote marks. A faithful paraphrase is flagged as not found. That errs on the side of telling Shajey "check this".
- "The Move" and "The Policy Question" are no longer the main scenarios. Their tests stay as regression tests for memory, the gate and the budget.
