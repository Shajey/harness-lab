# Lab note 006 (C3): Live members

- Date: 2026-11-30
- Increment: C3
- Cost so far: $0 (built and tested offline; the first live council is Shajey's to run)
- Decision record: [0008](../decisions/0008-live-provider-adapters.md)

## What it does now

`uv run council ask "your question" --live` runs the same council round as C2, but the members are the real models named in `config/harness.toml`: Claude (Sonnet 5.5) and ChatGPT (gpt-6.1-sol), with Claude as chair. Before anything is sent you see the worst-case cost and must answer `y`.

Without `--live`, nothing changed: stand-in members, no cost.

## How a live call flows

```mermaid
flowchart LR
    CLI["council ask --live"] -->|keys set?| K{env vars}
    K -- missing --> X["stop: nothing sent"]
    K -- present --> E["worst-case cost for the round"]
    E --> Y{"Send it? [y/N]"}
    Y -- no --> X
    Y -- yes --> R["convene(): 5 kernel turns"]
    R --> T["run_turn"]
    T --> B["budget ledger: check worst case"]
    B --> P["provider adapter"]
    P --> A["Anthropic SDK"]
    P --> O["OpenAI SDK"]
    A & O --> P2["reply in harness format"]
    P2 --> B2["ledger: record real cost"] --> TR["trace"]
```

## Architecture walkthrough

- **Factory with a safety catch.** `make_provider(spec, live=False)` builds the stand-in for free, but refuses a paid model unless the caller says `live=True`. Only the `--live` path does. This is the code version of the hard rule "no paid call without `--live`".
- **Adapters only translate.** The Anthropic and OpenAI adapters turn the harness's messages into each API's shape and back. They hold no budget or policy logic; that stays in the kernel, so both providers are governed the same way. This is the seam that will let Gemini join in C7 with one new file.
- **Keys never touch harness code.** Each SDK reads its own environment variable. The CLI only checks the variable exists, and refuses before building anything if it doesn't.
- **Two cost checks.** The CLI's round-level worst case (shown before your yes) and the ledger's per-call check (before each of the five calls). If the ledger refuses mid-round, the council stops and says where.
- **Reply limit is a cost setting.** `[council] max_tokens = 16000` caps each reply (thinking included) and sets the worst case. Lower it and the ceiling drops.
- **Honest failures.** A member who declines, or whose reply is cut off, is labelled as such in the transcript and to the chair.
- **Privacy defaults.** OpenAI is called with `store=False`. Claude has refusal fallback switched on so a falsely flagged request is retried by a fallback model instead of failing.

## Your first live council (tonight, on the Mac mini)

1. Create a key at console.anthropic.com (API Keys) and one at platform.openai.com (API keys). Give each a low monthly limit in its console, for example $10.
2. Store them in the macOS keychain once (you'll be prompted to paste; nothing is shown or saved in shell history):
   ```bash
   security add-generic-password -a "$USER" -s ANTHROPIC_API_KEY -w
   security add-generic-password -a "$USER" -s OPENAI_API_KEY -w
   ```
3. In the terminal where you'll run the council:
   ```bash
   export ANTHROPIC_API_KEY="$(security find-generic-password -a "$USER" -s ANTHROPIC_API_KEY -w)"
   export OPENAI_API_KEY="$(security find-generic-password -a "$USER" -s OPENAI_API_KEY -w)"
   cd ~/harness-lab && git switch main && git pull && uv sync
   uv run council ask "Should the harness store memory in SQLite or JSON?" --live
   ```
4. Read the worst case (about $1.08), answer `y`, and compare the printed real cost.

Before the first run, check the gpt-6.1-sol price on OpenAI's pricing page against `config/models.toml` (it was read on 2026-11-29). If it differs, change the numbers there; no code change is needed.

## Experiment

Lower the ceiling and watch the cost check respond, still offline:

```bash
# in config/harness.toml set: max_tokens = 4000
uv run council ask "Should the harness store memory in SQLite or JSON?" --live
```

With keys set, the worst case shown drops to roughly a quarter. Answer `n` and nothing is sent. Without keys, it stops before showing anything, which is the other safety catch.

## Predicted versus seen

| | Predicted | Seen |
| --- | --- | --- |
| Paid provider built without `--live` | refused | refused (test) |
| Missing keys | stops before any client is built | stops, names the missing variables (test) |
| Default answer at the prompt | no | no (test) |
| Worst case for today's council | under $2 | $1.08 |
| Real cost of one council | $0.10 to $0.30 | to be filled in after tonight's run |
| Claude and ChatGPT disagree on something substantive | likely | to be filled in |
