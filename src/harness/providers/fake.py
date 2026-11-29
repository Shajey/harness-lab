"""A provider that never calls a real model and never costs money.

Why this exists: we want to test the loop, the trace, the gate and the graders without
paying for model calls and without the randomness of a real model. The fake provider
answers from a script we write in advance, so a test can say exactly what the "model"
does and check that the harness reacts correctly.
"""

from __future__ import annotations

from collections.abc import Callable

from .base import ModelRequest, ModelResponse, Text, ToolCall, Usage

FAKE_MODEL_ID = "fake-scripted"


class ScriptExhausted(RuntimeError):
    """The harness asked for more model responses than the script provides."""


class FakeProvider:
    """Replays a fixed list of responses, one per call, and records every request."""

    def __init__(self, script: list[ModelResponse]):
        self._script = list(script)
        self.requests: list[ModelRequest] = []  # lets tests inspect what the model was sent

    def complete(self, request: ModelRequest) -> ModelResponse:
        self.requests.append(request)
        if not self._script:
            raise ScriptExhausted(f"Fake script ran out after {len(self.requests) - 1} calls")
        return self._script.pop(0)


class ResponderProvider:
    """Answers each request by calling a Python function. Used for the offline CLI."""

    def __init__(self, responder: Callable[[ModelRequest], ModelResponse]):
        self._responder = responder
        self.requests: list[ModelRequest] = []

    def complete(self, request: ModelRequest) -> ModelResponse:
        self.requests.append(request)
        return self._responder(request)


# --- Helpers for writing scripts readably ------------------------------------------


def say(text: str, input_tokens: int = 100, output_tokens: int = 20) -> ModelResponse:
    """A scripted reply that ends the turn with some text."""
    return ModelResponse(
        content=[Text(text)],
        stop_reason="end_turn",
        usage=Usage(input_tokens=input_tokens, output_tokens=output_tokens),
        model_id=FAKE_MODEL_ID,
    )


def call_tool(
    name: str, tool_input: dict, call_id: str = "call_1", preamble: str = ""
) -> ModelResponse:
    """A scripted reply in which the model asks for one tool call."""
    content = [Text(preamble)] if preamble else []
    content.append(ToolCall(id=call_id, name=name, input=tool_input))
    return ModelResponse(
        content=content,
        stop_reason="tool_use",
        usage=Usage(input_tokens=100, output_tokens=30),
        model_id=FAKE_MODEL_ID,
    )
