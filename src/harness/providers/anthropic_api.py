"""Live adapter for Anthropic's Messages API (Claude).

Why this exists: the harness speaks its own message format (providers/base.py). This file
is the only place that knows Anthropic's request and response shapes, so the council and
the kernel never import the SDK.

Scope today: text in, text out. That is all a council member or chair needs. Tool calls
over the live API arrive with the live kernel increment; until then a request with tools
is refused rather than silently dropping them.

The API key is read by the SDK from the ANTHROPIC_API_KEY environment variable. This file
never reads, stores or prints it.
"""

from __future__ import annotations

from typing import Any

from harness.config import ModelSpec

from .base import Message, ModelRequest, ModelResponse, StopReason, Text, Usage

FALLBACK_BETA = "server-side-fallback-2026-07-01"

# Anthropic's stop reasons, mapped onto the harness's smaller set.
_STOP_REASONS: dict[str, StopReason] = {
    "end_turn": "end_turn",
    "stop_sequence": "end_turn",
    "pause_turn": "end_turn",
    "tool_use": "tool_use",
    "max_tokens": "max_tokens",
    "model_context_window_exceeded": "max_tokens",
    "refusal": "refusal",
}


class AnthropicProvider:
    def __init__(self, spec: ModelSpec, client: Any = None):
        if client is None:
            import anthropic  # imported here so offline runs never load the SDK

            client = anthropic.Anthropic()
        self._client = client
        self._spec = spec

    def complete(self, request: ModelRequest) -> ModelResponse:
        if request.tools:
            raise NotImplementedError("Tool use over the live Anthropic adapter is not built yet.")
        params = {
            "model": self._spec.model_id,
            "max_tokens": request.max_tokens,
            "system": request.system,
            "messages": [_to_api(message) for message in request.messages],
        }
        if self._spec.server_fallback:
            # If a safety classifier declines, the API reruns the request on a fallback
            # model inside the same call, instead of returning an empty refusal.
            response = self._client.beta.messages.create(
                betas=[FALLBACK_BETA], fallbacks="default", **params
            )
        else:
            response = self._client.messages.create(**params)

        # Thinking blocks (if any) are the model's private reasoning; only text is the answer.
        text = "".join(block.text for block in response.content if block.type == "text")
        usage = response.usage
        return ModelResponse(
            content=[Text(text)],
            stop_reason=_STOP_REASONS.get(response.stop_reason or "end_turn", "end_turn"),
            usage=Usage(
                input_tokens=usage.input_tokens,
                output_tokens=usage.output_tokens,
                cache_read_tokens=usage.cache_read_input_tokens or 0,
                cache_write_tokens=usage.cache_creation_input_tokens or 0,
            ),
            model_id=response.model,
        )


def _to_api(message: Message) -> dict:
    texts = [block.text for block in message.content if isinstance(block, Text)]
    if len(texts) != len(message.content):
        raise NotImplementedError("Only text messages are supported by this adapter so far.")
    return {"role": message.role, "content": [{"type": "text", "text": t} for t in texts]}
