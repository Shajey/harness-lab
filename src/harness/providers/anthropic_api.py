"""Adapter for Claude models through Anthropic's official Python SDK.

Its only job is translation: the harness's own message format in, the harness's own
response format out. Everything else (budget, trace, gate) happens outside, in the
kernel, so it applies the same way to every provider.

Notes on current Claude models (checked 2026-11-30):
    * No sampling parameters are sent: temperature, top_p and top_k are rejected.
    * Thinking is on by default and bills as output tokens. Thinking blocks are not
      passed back to the harness, which is fine for single-shot calls such as council
      members. Multi-step tool loops on these models should keep them; that is noted
      for when the kernel's tool loop goes live.
    * Server-side refusal fallback is enabled ("default" mode), so a request a safety
      classifier declines is retried on a fallback model inside the same call. If the
      whole chain declines, stop_reason is "refusal" and the text may be empty.
"""

from __future__ import annotations

import anthropic

from harness.config import ModelSpec

from .base import Message, ModelRequest, ModelResponse, Text, ToolCall, ToolResult, Usage

FALLBACK_BETA = "server-side-fallback-2026-07-01"


class AnthropicProvider:
    def __init__(self, spec: ModelSpec, client=None):
        self.spec = spec
        # The SDK reads ANTHROPIC_API_KEY itself. The key never passes through harness
        # code, so it cannot leak into a trace. Tests pass a stand-in client instead.
        self.client = client if client is not None else anthropic.Anthropic()

    def complete(self, request: ModelRequest) -> ModelResponse:
        kwargs = {}
        if request.tools:
            kwargs["tools"] = [
                {"name": t.name, "description": t.description, "input_schema": t.input_schema}
                for t in request.tools
            ]
        response = self.client.beta.messages.create(
            model=self.spec.model_id,
            max_tokens=request.max_tokens,
            system=request.system,
            messages=[_to_anthropic(m) for m in request.messages],
            betas=[FALLBACK_BETA],
            fallbacks="default",
            **kwargs,
        )
        content = []
        for block in response.content:
            if block.type == "text":
                content.append(Text(block.text))
            elif block.type == "tool_use":
                content.append(ToolCall(block.id, block.name, dict(block.input)))
            # thinking and fallback blocks are not part of the harness's format
        usage = response.usage
        return ModelResponse(
            content=content,
            stop_reason=response.stop_reason or "end_turn",
            usage=Usage(
                input_tokens=usage.input_tokens,
                output_tokens=usage.output_tokens,
                cache_read_tokens=usage.cache_read_input_tokens or 0,
                cache_write_tokens=usage.cache_creation_input_tokens or 0,
            ),
            model_id=response.model,
        )


def _to_anthropic(message: Message) -> dict:
    blocks = []
    for block in message.content:
        if isinstance(block, Text):
            blocks.append({"type": "text", "text": block.text})
        elif isinstance(block, ToolCall):
            blocks.append({"type": "tool_use", "id": block.id, "name": block.name,
                           "input": block.input})
        elif isinstance(block, ToolResult):
            blocks.append({"type": "tool_result", "tool_use_id": block.tool_call_id,
                           "content": block.content, "is_error": block.is_error})
    return {"role": message.role, "content": blocks}
