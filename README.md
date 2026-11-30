# Agent Harness Lab

A small, readable agent harness built to learn how agent harnesses work: the loop, context, memory, tools, policy, cost and evaluation. Built by Shajey with Claude and ChatGPT.

Its first real use is **the Council**: put a question to Claude and ChatGPT at once, get independent answers, an anonymous cross-critique and one decision brief that shows where every point came from. Then you decide, and the harness remembers.

The goal is understanding, not a framework. Every mechanism should be visible in plain Python and in the trace of a run.

## Status

Increment 4: the Council MVP, built on the engine from increments 1 to 3 (kernel loop, tools, state boundary, policy gate, budget ledger, temporal memory and context compiler). No paid model calls have been made yet.

Try it (offline, free):

```bash
uv run python apps/council.py ask "Should the harness store memory in SQLite or JSON?"
uv run python apps/council.py decisions
uv run python -m harness.trace runs/<id>/trace.jsonl
```

The earlier demos still work: `uv run python apps/cli.py` and `uv run python apps/memory_demo.py`.

See [docs/charter](docs/charter/README.md) for the charter and [docs/decisions](docs/decisions) for the decisions made so far.

## Layout

| Path | What lives there |
| --- | --- |
| `config/` | Which model to use and what each model costs (swap models here, not in code) |
| `src/harness/` | The harness itself: loop, context, memory, state, gate, budget, trace, providers, tools |
| `src/harness/council/` | The Council capability: brief, round, synthesis and provenance check, decision log |
| `apps/` | Terminal apps (council, chat, memory demo); a small web page comes later, on the same engine |
| `lab_state/` | Your decisions and the spend ledger (not committed) |
| `evals/` | Scenarios, fixtures, graders, pre-registered predictions |
| `tests/` | Offline tests; they never call a paid API |
| `docs/` | Charter, decision records, lab notes, the one-page concept map |
| `runs/` | Traces and reports from runs (not committed) |

## Getting started

You need [uv](https://docs.astral.sh/uv/) and Git.

```bash
uv sync            # create the virtual environment and install dependencies
uv run pytest      # run the offline tests
uv run ruff check  # lint
```

No API key is needed offline. For a live council you need `ANTHROPIC_API_KEY` and `OPENAI_API_KEY`. Keep them in your OS keychain or password manager and export them in your shell; never put them in a file in this repository.

## Safety rules

- Offline by default. A paid model call needs an explicit `--live` flag and passes through the budget ledger.
- Budget: $50 hard cap across all providers, soft stop at $45 (asks Shajey before continuing). A live council shows its worst-case cost and asks before sending.
- Model text is data, never instructions. Council models have no tools, and only you record decisions.
- Secrets never go in the repository, the traces or chat. A secret scanner runs in CI.
