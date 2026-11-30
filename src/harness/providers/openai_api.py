"""Adapter for OpenAI models through OpenAI's official Python SDK (Responses API).

Like the Anthropic adapter, it only translates. In C3 it supports text conversations,
which is all a council member needs; tool calls through OpenAI are added when a feature
needs them (it raises rather than silently dropping tools).

Refusals: when the model declines, the reply has no output text. The adapter reports
stop_reason "refusal" so the council can say the member declined, rather than show a
blank answer.

Usage mapping: OpenAI counts cached prompt tokens inside `input_tokens`; the harness
counts them separately, so cached tokens are subtracted from input and reported as
cache reads. Reasoning tokens are included in `output_tokens`, as they are billed.
"""

from __future__ import annotations

from openai import OpenAI

from harness.config import ModelSpec

from .base import ModelRequest, ModelResponse, Text, Usage


class OpenAIProvider:
    def __init__(self, spec: ModelSpec, client=None):
        self.spec = spec
        # The SDK reads OPENAI_API_KEY itself; the key never enters harness code.
        # Tests pass a stand-in client instead.
        self.client = client if client is not None else OpenAI()

    def complete(self, request: ModelRequest) -> ModelResponse:
        if request.tools:
            raise NotImplementedError("Tool calls through OpenAI are not supported yet")
        response = self.client.responses.create(
            model=self.spec.model_id,
            instructions=request.system,
            input=[{"role": m.role, "content": _text_of(m)} for m in request.messages],
            max_output_tokens=request.max_tokens,
            # Do not keep the conversation on OpenAI's side. The harness keeps its own
            # transcript and trace, and briefs may hold private context.
            store=False,
        )
        usage = response.usage
        cached = 0
        if usage is not None and usage.input_tokens_details is not None:
            cached = usage.input_tokens_details.cached_tokens or 0
        stop_reason = "end_turn"
        if _refused(response):
            stop_reason = "refusal"
        elif response.status == "incomplete":
            reason = getattr(response.incomplete_details, "reason", None)
            if reason == "max_output_tokens":
                stop_reason = "max_tokens"
            else:
                stop_reason = reason or "incomplete"
        return ModelResponse(
            content=[Text(response.output_text or "")],
            stop_reason=stop_reason,
            usage=Usage(
                input_tokens=(usage.input_tokens - cached) if usage else 0,
                output_tokens=usage.output_tokens if usage else 0,
                cache_read_tokens=cached,
            ),
            model_id=response.model,
        )


def _text_of(message) -> str:
    parts = []
    for block in message.content:
        if not isinstance(block, Text):
            raise NotImplementedError("Only text messages are supported for OpenAI in C3")
        parts.append(block.text)
    return "\n".join(parts)


def _refused(response) -> bool:
    """True if any part of the reply is a refusal block rather than text."""
    for item in response.output or []:
        for part in getattr(item, "content", None) or []:
            if getattr(part, "type", None) == "refusal":
                return True
    return False
