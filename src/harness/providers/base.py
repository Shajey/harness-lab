"""The harness's own message format, independent of any model provider.

Why this exists: every provider (Anthropic, OpenAI, Google) has its own request and
response shapes. If the kernel spoke one provider's format, swapping models would mean
rewriting the kernel. Instead the kernel speaks this small format, and each provider
adapter translates it to and from its API. This is the seam that makes models swappable.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

# --- Content blocks: the pieces a message is made of -------------------------------


@dataclass(frozen=True)
class Text:
    text: str


@dataclass(frozen=True)
class ToolCall:
    """The model asks the harness to run a tool."""

    id: str  # unique per call, so the result can be matched to it
    name: str
    input: dict[str, Any]


@dataclass(frozen=True)
class ToolResult:
    """The harness reports back what happened when it ran (or refused) a tool."""

    tool_call_id: str
    content: str
    is_error: bool = False


Block = Text | ToolCall | ToolResult


@dataclass(frozen=True)
class Message:
    role: Literal["user", "assistant"]
    content: list[Block]


# --- Tool descriptions the model sees -----------------------------------------------


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    input_schema: dict[str, Any]  # JSON Schema for the tool's input


# --- One request and one response ----------------------------------------------------


@dataclass(frozen=True)
class ModelRequest:
    system: str
    messages: list[Message]
    tools: list[ToolSpec] = field(default_factory=list)
    max_tokens: int = 4096


@dataclass(frozen=True)
class Usage:
    """Token counts reported by the provider. The budget ledger turns these into dollars."""

    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0


StopReason = Literal["end_turn", "tool_use", "max_tokens", "refusal"]


@dataclass(frozen=True)
class ModelResponse:
    content: list[Block]
    stop_reason: StopReason
    usage: Usage
    model_id: str  # the model the provider says actually answered

    def text(self) -> str:
        return "".join(b.text for b in self.content if isinstance(b, Text))

    def tool_calls(self) -> list[ToolCall]:
        return [b for b in self.content if isinstance(b, ToolCall)]


class Provider(Protocol):
    """Anything that can answer a ModelRequest. One implementation per provider."""

    def complete(self, request: ModelRequest) -> ModelResponse: ...
