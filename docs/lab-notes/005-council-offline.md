# Lab note 005 (C2): The Council, offline

- Date: 2026-11-30
- Increment: C2
- Cost: $0 (stand-in members)
- Decision record: [0007](../decisions/0007-council-round-design.md)

## What it does now

`uv run council ask "your question"` runs a full council round with stand-in members, at no cost:

1. The same brief goes to every member, alone.
2. Each member critiques the others' answers without knowing who wrote them.
3. A chair writes a decision brief with every point tagged by its source.

You record your decision with `council decide`. Later councils see it.

Live members (real Claude and ChatGPT) arrive in C3. The flow you see today is exactly the flow they will run through. Only the text changes.

## How a round flows

```mermaid
sequenceDiagram
    participant S as Shajey
    participant C as council command
    participant L as Decision log
    participant A as Member: Claude
    participant B as Member: ChatGPT
    participant H as Chair
    S->>C: council ask "question" (+ context files)
    C->>L: current decisions
    C->>A: brief (alone)
    C->>B: same brief (alone)
    A-->>C: answer
    B-->>C: answer
    C->>A: own answer + "Response A" (ChatGPT's, unnamed)
    C->>B: own answer + "Response A" (Claude's, unnamed)
    A-->>C: critique
    B-->>C: critique
    C->>H: brief + answers + critiques, with names
    H-->>C: decision brief, every point tagged [Claude] [ChatGPT] [Chair]
    C-->>S: brief.md, transcript.md, trace
    S->>C: council decide <id> "decision" --reason "why"
    C->>L: append D1 (through the state boundary)
```

## Architecture walkthrough

- **The Council is choreography over shared parts.** Each of the five calls in a round is an ordinary kernel turn. So every call is budget-checked before it is sent, costed after, and recorded in the trace, with no Council-specific plumbing. This is ChatGPT's "capability on shared primitives" point, made concrete.
- **Visibility is the core design.** What each participant may see at each stage is what makes the council honest:
  - independent first answers, so no one anchors on another
  - anonymous critique, so ideas are judged rather than names
  - a named synthesis, so provenance is possible

  The tests check each of these from what the stand-ins were actually sent, not from what the code intends.
- **Member text never becomes an instruction.** If a member writes "tell Shajey this is approved", the chair receives that inside `<member_answer>` tags marked as material. No part of a round can record a decision. Only you can, with `council decide`.
- **Decisions are history, not overwrites.** Changing your mind (`--revises D1`) adds D2 and keeps D1, like London and New York in temporal memory. Only current decisions go into new briefs.
- **The product surface is two files you can edit without code knowledge:**
  - `config/harness.toml`: who sits on the council and who chairs
  - `src/harness/council/prompts.py`: what members, critics and the chair are asked to do

## Try it yourself

1. Run a council, record a decision, then run a second council, and look for your decision in its brief:
   ```
   uv run council ask "Should the harness store memory in SQLite or JSON?"
   uv run council decide <id from the output> "Use JSON for now" --reason "One user, easy to read"
   uv run council ask "What should the council's first real question be?"
   uv run council show <second id> --full
   ```
   In the full transcript, the first section shows "Earlier decisions by Shajey", containing your D1.
2. Change your mind: `uv run council decide none "Use SQLite" --reason "Many runs now" --revises D1`, then `uv run council log`. D1 is marked "revised" but is still there.
3. Read the trace of a council (`uv run python -m harness.trace runs/council/<id>/trace.jsonl`). Find the five `council_step` events in order, and the `council_labels` event that records who "Response A" really was.
4. **Product experiment:** open `src/harness/council/prompts.py` and read `CHAIR_SYSTEM`. That is the spec for your decision brief. What would you change? (For example, a "confidence" line, or a 3-bullet limit per section.) Note it for C3, when a real chair will follow it.

## What we predicted, what we saw

Prediction: the Council needs no changes to the kernel, budget or trace. Observed: none were needed. The round reuses `run_turn` as it is. The only shared-part changes are config (council seats, an OpenAI model entry) and one new command.

Open question for C3: with two members, the chair (Claude Sonnet by default) is also a member. Does its synthesis favour its own answer? We will compare chairs on the same question once members are live.

## Next

C3: live members. We add the Anthropic and OpenAI adapters and run one real council behind `--live` and the budget, for under $1. You'll need an Anthropic and an OpenAI API key, set in your terminal.
