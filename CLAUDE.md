# Working rules for Claude in this repository

This is a learning lab. Shajey's goal is mastery of agent harness engineering, not just working code. Shajey is comfortable with concepts and less so with Python syntax, so code must be easy to read and every change must be explained.

## How to work

- Work in small increments that match the plan in `docs/charter/README.md`. One increment per pull request.
- Every increment ends with: a diagram (Mermaid in the lab note), a walkthrough of the real code and data flow, one guided change or injected fault Shajey can try, and a short lab note in `docs/lab-notes/`.
- Prefer plain, explicit Python over clever Python. Short functions, descriptive names, docstrings that say *why*. Comments explain mechanisms, not syntax.
- No agent frameworks. The official provider SDK is the only model dependency.
- Record any architectural choice as a decision record in `docs/decisions/` (next number, short, with alternatives considered).

## Hard rules

- Never make a paid model call unless the command was run with `--live` and Shajey approved that run. Tests use the fake provider only.
- All model calls go through the provider adapter and the budget ledger. Never call an SDK directly from the kernel or a tool.
- Never write API keys, tokens or other secrets to files, traces, logs or chat. Read keys only from environment variables.
- Model names and prices live in `config/`, never hard-coded elsewhere.
- Synthetic data only in Milestone 1.
- Do not push to `main` directly after the initial bootstrap commit; open a pull request.

## Commands

```bash
uv sync
uv run pytest
uv run ruff check
```
