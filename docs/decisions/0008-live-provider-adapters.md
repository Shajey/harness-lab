# 0008: Live members through provider adapters

Date: 2026-11-30. Status: accepted.

## Context

C3 connects the Council to real models: Claude (Anthropic API) and ChatGPT (OpenAI API). The hard rules say every model call goes through a provider adapter and the budget ledger, and that nothing paid runs without `--live` and Shajey's yes.

## Decision

1. **One adapter per provider, using that provider's official SDK** (`anthropic`, `openai`). An adapter only translates between the harness's own message format and the API. Budget, trace and gate stay in the kernel, so they apply identically to every provider.
2. **The factory refuses paid providers unless `live=True`.** Only the `--live` command path passes it. A test or a careless caller gets an error before any client exists.
3. **Keys stay with the SDKs.** Each SDK reads its own environment variable. The harness only checks that the variable is set, so a key never passes through harness code, traces or logs.
4. **A live run is approved per run.** Before sending, the CLI shows a worst-case cost for the whole round (every reply at its full length limit, every prompt carrying all earlier replies) and asks `Send it? [y/N]`; the default is no. The ledger also checks each call on its own.
5. **Claude specifics.** No sampling parameters (current models reject them). Server-side refusal fallback is on, so a request a safety classifier declines is retried on a fallback model inside the same call. Thinking blocks are dropped from the reply: fine for single-shot council calls, but a multi-step tool loop on these models must keep them, which is recorded here for when the agent loop goes live.
6. **OpenAI specifics.** The Responses API with `store=False`, so OpenAI does not keep the conversation. Cached prompt tokens are separated from fresh ones so they are not priced twice. Tools through OpenAI raise an error rather than being silently dropped.
7. **A member who declines or runs out of room is named as such** in the transcript and to the chair, instead of passing on a blank or half answer.

## Alternatives considered

- **One multi-provider client library** (e.g. an OpenAI-compatible gateway). Less code, but it hides per-provider behaviour (refusals, caching, thinking) that the lab wants to see, and it breaks the "official SDK only" rule.
- **Raw HTTP.** No dependency, but we would re-implement retries, timeouts and typed errors that the SDKs already provide.
- **Confirmation by a `--yes` flag instead of a prompt.** Faster, but a flag in shell history can approve a run Shajey never looked at. The prompt can be revisited when the browser view adds its own confirm button.

## Consequences

- Adding Gemini (C7) is one more adapter file and one config entry.
- The worst-case estimate is deliberately pessimistic (about $1.10 for today's council), so the prompt overstates cost; the real cost is printed after each run.
