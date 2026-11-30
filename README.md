# Agent Harness Lab

A small, readable agent harness built to learn how agent harnesses work: the loop, context, memory, tools, policy, cost and evaluation. Built by Shajey with Claude and ChatGPT.

Its first product is **the Council**: you ask a question once, several AI models (Claude and ChatGPT first) answer independently, critique each other anonymously, and a chair writes a decision brief that credits every point to its source. You decide, and the decision is remembered. See [docs/charter](docs/charter/README.md).

The goal is understanding, not a framework. Every mechanism should be visible in the trace of a run.

## Status

Shared harness parts are built, and the Council runs offline with stand-in members or live with real Claude and ChatGPT (`--live`, asks before spending; see lab note 006).

Try the Council offline: `uv run council ask "your question"` (stand-in members, no cost), then `uv run council decide <id> "decision" --reason "why"`.

Or use the web app: build it once with `cd web && npm install && npm run build`, then run `uv run council-web` and open http://127.0.0.1:8765. See [lab note 008](docs/lab-notes/008-council-web-app.md).

Other demos: `uv run python apps/cli.py`, then read the trace with `uv run python -m harness.trace runs/<run_id>/trace.jsonl`. For memory across sessions: `uv run python apps/memory_demo.py`. For an offline evaluation run: `uv run python -m evals.runner --scenario the_move --config C --fake good`.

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

No API key is needed until increment C3 (live Council members, which need an Anthropic and an OpenAI key). Keep keys in your OS keychain or password manager and export them in your shell; never put them in a file in this repository.

## Safety rules

- Offline by default. A paid model call needs an explicit `--live` flag and passes through the budget ledger.
- Budget: $50 hard cap across all providers, soft stop at $45 (asks Shajey before continuing).
- Council briefs go to external model providers: no secrets or other people's personal data in a brief. Test fixtures stay synthetic.
- Nothing is published, merged or acted on without Shajey's explicit approval.
- Secrets never go in the repository, the traces or chat. A secret scanner runs in CI.
