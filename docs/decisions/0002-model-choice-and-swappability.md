# ADR-0002: Model choice and swappability

- Status: accepted
- Date: 2026-11-29
- Deciders: Shajey, with input from Claude and ChatGPT

## Decision

1. **Primary model: Claude Haiku 5.5** for development and acceptance runs. **Ceiling model: Claude Sonnet 5.5** for one comparison on the critical checks.
2. **Models are swappable by configuration.** No code outside `config/` and `src/harness/providers/` may name a model or a provider.

## How swappability works

| Piece | Where | Role |
| --- | --- | --- |
| Model catalogue | `config/models.toml` | Every model the harness may use: provider, exact API ID, prices, date prices were checked |
| Role aliases | `config/harness.toml` | Which model plays which role (`primary`, `ceiling`, `offline`) |
| Provider adapter | `src/harness/providers/` (increment 1) | Translates between the harness's own message format and one provider's API. One file per provider |
| Budget ledger | `src/harness/budget.py` (increment 2) | Reads prices from the catalogue, so a new model is priced correctly with no code change |
| Trace | `src/harness/trace.py` (increment 1) | Records the model name and the model ID the provider reports on every call, so results are never attributed to the wrong model |

To **upgrade** a model (for example a newer Haiku): add it to `models.toml` with its prices and point `primary` at it. To **switch provider**: write one adapter file, add the models to the catalogue, change the alias. The loop, tools, memory, gate and graders do not change. A test (`tests/test_config.py`) checks that switching the primary alias is a config-only change.

The harness must never silently substitute a model: if the provider reports a different model ID from the one requested, the trace records it and the run is flagged.

## Why Haiku 5.5 as primary

- Prices checked on 2026-11-29: $0.10 input, $0.01 cached input, $0.50 output per million tokens (prompts up to 100k tokens). The planned M1 runs cost a few dollars, leaving room for debugging and a stronger-model comparison inside the $50 cap.
- A weaker model fails more often, which makes the harness's contribution measurable. Comparing with Sonnet 5.5 shows how much of that contribution survives a stronger model.
- Conflict of interest: this recommendation came from Claude, an Anthropic model. ChatGPT was asked to challenge it, and Gemini 3.8 Flash and gpt-6.1-terra were listed as alternatives.

## Known constraints of the current Anthropic API

- `temperature`, `top_p` and `top_k` are rejected, so runs cannot be made deterministic through sampling. Reproducibility comes from fixed fixtures, a pinned model ID, recorded responses and repeated runs.
- Forced tool choice is rejected on some current models; use automatic tool choice with strict tool schemas.
- Thinking tokens are billed as output; record the effort setting in every trace event.

## What would make us revisit this

Haiku 5.5 failing basic tool use more than occasionally in the smoke test, or a price change large enough to break the budget plan.
