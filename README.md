# Agent Harness Lab

A small, readable agent harness built to learn how agent harnesses work: the loop, context, memory, tools, policy, cost and evaluation. Built by Shajey with Claude and ChatGPT.

The goal is understanding, not a framework. Every mechanism should be visible in plain Python and in the trace of a run.

## Status

Milestone 1, increment 3: kernel loop, tools (mock calendar, handbook), state boundary, policy gate, budget ledger, temporal memory and context compiler. No paid model calls yet.

Try the Council offline: `uv run council ask "your question"` (stand-in members, no cost), then `uv run council decide <id> "decision" --reason "why"`.

Other demos: `uv run python apps/cli.py`, then read the trace with `uv run python -m harness.trace runs/<run_id>/trace.jsonl`. For memory across sessions: `uv run python apps/memory_demo.py`.

See [docs/charter](docs/charter/README.md) for the charter and [docs/decisions](docs/decisions) for the decisions made so far.

## Layout

| Path | What lives there |
| --- | --- |
| `config/` | Which model to use and what each model costs (swap models here, not in code) |
| `src/harness/` | The harness itself: loop, context, memory, state, gate, budget, trace, providers, tools |
| `apps/` | The two interfaces: terminal chat and a small web page, both on the same kernel |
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

No API key is needed until increment 5 (the first live smoke test). When it is, keep it in your OS keychain or password manager and export it in your shell; never put it in a file in this repository.

## Safety rules

- Offline by default. A paid model call needs an explicit `--live` flag and passes through the budget ledger.
- Budget: $50 hard cap for Milestone 1, soft stop at $45 (asks Shajey before continuing).
- Synthetic data only in Milestone 1. No real personal data, no real external writes.
- Secrets never go in the repository, the traces or chat. A secret scanner runs in CI.
