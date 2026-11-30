"""Live adapter for OpenAI's Chat Completions API (ChatGPT models).

Why this exists: the same reason as anthropic_api.py. The council can seat a ChatGPT
member only if something translates our message format into OpenAI's and back. Nothing
outside this file knows OpenAI's shapes.

Scope today: text in, text out, which is all a council member needs.

The API key is read by the SDK from the OPENAI_API_KEY environment variable. This file
never reads, stores or prints it.
"""

from __future__ import annotations

from typing import Any

from harness.config import ModelSpec

from .base import Message, ModelRequest, ModelResponse, StopReason, Text, Usage

_STOP_REASONS: dict[str, StopReason] = {
    "stop": "end_turn",
    "length": "max_tokens",
    "tool_calls": "tool_use",
    "function_call": "tool_use",
    "content_filter": "refusal",
}


class OpenAIProvider:
    def __init__(self, spec: ModelSpec, client: Any = None):
        if client is None:
            import openai  # imported here so offline runs never load the SDK

            client = openai.OpenAI()
        self._client = client
        self._spec = spec

    def complete(self, request: ModelRequest) -> ModelResponse:
        if request.tools:
            raise NotImplementedError("Tool use over the live OpenAI adapter is not built yet.")
        messages = [{"role": "system", "content": request.system}]
        messages += [_to_api(message) for message in request.messages]
        response = self._client.chat.completions.create(
            model=self._spec.model_id,
            messages=messages,
            max_completion_tokens=request.max_tokens,
        )
        choice = response.choices[0]
        usage = response.usage
        details = usage.prompt_tokens_details
        cached = (details.cached_tokens or 0) if details is not None else 0
        return ModelResponse(
            content=[Text(choice.message.content or "")],
            stop_reason=_STOP_REASONS.get(choice.finish_reason, "end_turn"),
            # OpenAI counts cached tokens inside prompt_tokens. The ledger prices them
            # separately, so split them out to avoid charging them twice.
            usage=Usage(
                input_tokens=usage.prompt_tokens - cached,
                output_tokens=usage.completion_tokens,
                cache_read_tokens=cached,
            ),
            model_id=response.model,
        )


def _to_api(message: Message) -> dict:
    texts = [block.text for block in message.content if isinstance(block, Text)]
    if len(texts) != len(message.content):
        raise NotImplementedError("Only text messages are supported by this adapter so far.")
    return {"role": message.role, "content": "".join(texts)}
