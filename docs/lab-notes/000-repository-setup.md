# Lab note 000: Repository setup

- Date: 2026-11-29
- Increment: 0
- Cost: $0 (no model calls)

## What we built

The repository skeleton, the working rules for Claude (`CLAUDE.md`), two decision records, a one-page concept map, CI that runs tests and a secret scan, and the model configuration that makes models swappable.

## The one mechanism worth understanding in this increment

**Models are data, not code.** `config/models.toml` lists every model with its prices. `config/harness.toml` maps roles (`primary`, `ceiling`, `offline`) to models. `src/harness/config.py` loads both and refuses to start if an alias points at a model that does not exist.

```mermaid
flowchart LR
    H[harness.toml<br/>primary = claude-haiku-5-5] --> L[load_config]
    M[models.toml<br/>prices and API IDs] --> L
    L --> S[ModelSpec for 'primary']
    S --> A[Provider adapter, later]
    S --> B[Budget ledger, later]
```

## Try it yourself

1. Run `uv sync` and then `uv run pytest`. Three tests should pass.
2. In `config/harness.toml`, change `primary` to `"claude-sonnet-5-5"` and run the tests again. `test_real_config_loads` fails, because it pins the expected model. That failure is the point: it shows the change took effect through config alone. Change it back.
3. Change `primary` to a name that is not in `models.toml` and run `uv run python -c "from harness.config import load_config; load_config()"`. Read the error: the harness refuses to start rather than guessing.

## What we predicted, what we saw

Nothing to measure yet. The first predictions are written in increment 4, before the first live run.

## Next

Increment 1: the kernel loop with a fake provider, the trace, a fixed clock and a terminal chat.
