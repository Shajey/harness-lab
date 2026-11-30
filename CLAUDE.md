# Working rules for Claude in this repository

This is a learning lab. Shajey's goal is mastery of agent harness engineering, learned as a product manager and architect, not as a Python developer. Claude Code writes the code. Shajey sets direction, reviews behaviour and design, and decides. Code must still be easy to read, but explanations are about architecture, behaviour and trade-offs, not syntax.

The product is **the Council** (see `docs/charter/README.md`): a harness that convenes several AI models on Shajey's ideas, has them critique each other, and gives Shajey an attributed decision brief. The Council is a capability built on shared harness parts (loop, providers, budget, memory, gate, trace), not a rewrite of them.

## How to work

- Work in small increments that match the plan in `docs/charter/README.md`. One increment per pull request.
- Every increment ends with a short lab note in `docs/lab-notes/` containing: a diagram (Mermaid), a walkthrough of the architecture and data flow (what each part does and why, not line-by-line code), one experiment Shajey can run from the command line (a configuration change, an injected fault, or a comparison), and what we predicted versus what we saw.
- Prefer plain, explicit Python over clever Python. Short functions, descriptive names, docstrings that say *why*. Comments explain mechanisms, not syntax.
- No agent frameworks. Each provider's official SDK is the only model dependency for that provider.
- Record any architectural choice as a decision record in `docs/decisions/` (next number, short, with alternatives considered).

## Hard rules

- Never make a paid model call unless the command was run with `--live` and Shajey approved that run. Tests use the fake provider only.
- All model calls go through the provider adapter and the budget ledger. Never call an SDK directly from the kernel or a tool.
- Never write API keys, tokens or other secrets to files, traces, logs or chat. Read keys only from environment variables.
- Model names and prices live in `config/`, never hard-coded elsewhere.
- Council briefs are sent to external model providers. Never include secrets or other people's personal data in a brief, and warn Shajey if a requested context file looks like it contains either. Test fixtures stay synthetic.
- Do not push to `main` directly after the initial bootstrap commit; open a pull request.

## Commands

```bash
uv sync
uv run pytest
uv run ruff check
uv run council-web            # the web app on http://127.0.0.1:8765 (offline unless --live)
cd web && npm test && npm run build   # front end: tests and build
```

The browser app never calls a model; it talks only to the local server, which runs the same engine as `council ask` (ADR-0010, `docs/api/council-api.md`).
