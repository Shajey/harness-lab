"""The budget ledger: refuses a model call before it can overspend.

Why before and not after: once a call is sent, its cost is spent. So before every call the
ledger computes the worst case (every prompt token at the input price, plus the maximum
output tokens at the output price) and refuses if spending so far plus that worst case
would cross a limit. After the call it records the actual cost from the reported usage.

Spend is kept in a small JSON file so it survives across runs. Prices come from
config/models.toml, so a new model is priced correctly without code changes.
"""

from __future__ import annotations

import json
from pathlib import Path

from .config import BudgetSettings, ModelSpec
from .providers.base import ModelRequest, Text, ToolCall, ToolResult, Usage

CHARS_PER_TOKEN_ESTIMATE = 3.0  # deliberately low, so token estimates err on the high side
PER_MESSAGE_OVERHEAD_TOKENS = 10


class BudgetExceeded(RuntimeError):
    """The call could push spending past the hard cap. It was not sent."""


class SoftStopReached(RuntimeError):
    """The call could push spending past the soft stop. Ask Shajey before continuing."""


def estimate_input_tokens(request: ModelRequest) -> int:
    """A conservative (high) estimate of prompt tokens, without calling any API."""
    chars = len(request.system)
    for message in request.messages:
        for block in message.content:
            if isinstance(block, Text):
                chars += len(block.text)
            elif isinstance(block, ToolCall):
                chars += len(block.name) + len(json.dumps(block.input))
            elif isinstance(block, ToolResult):
                chars += len(block.content)
    for tool in request.tools:
        chars += len(tool.name) + len(tool.description) + len(json.dumps(tool.input_schema))
    overhead = PER_MESSAGE_OVERHEAD_TOKENS * (len(request.messages) + len(request.tools) + 1)
    return int(chars / CHARS_PER_TOKEN_ESTIMATE) + overhead


def worst_case_cost(model: ModelSpec, request: ModelRequest) -> float:
    input_cost = estimate_input_tokens(request) * model.input_per_mtok / 1_000_000
    output_cost = request.max_tokens * model.output_per_mtok / 1_000_000
    return input_cost + output_cost


def actual_cost(model: ModelSpec, usage: Usage) -> float:
    return (
        usage.input_tokens * model.input_per_mtok
        + usage.cache_read_tokens * model.cached_input_per_mtok
        + usage.cache_write_tokens * model.cache_write_per_mtok
        + usage.output_tokens * model.output_per_mtok
    ) / 1_000_000


class BudgetLedger:
    def __init__(self, settings: BudgetSettings, path: Path):
        self.settings = settings
        self.path = path
        self.soft_stop_approved = False  # set only after Shajey says to continue

    def spent(self) -> float:
        if not self.path.exists():
            return 0.0
        return json.loads(self.path.read_text())["spent_usd"]

    def check(self, model: ModelSpec, request: ModelRequest) -> float:
        """Raise if the call might overspend; otherwise return its worst-case cost."""
        worst = worst_case_cost(model, request)
        projected = self.spent() + worst
        if projected > self.settings.hard_cap_usd:
            raise BudgetExceeded(
                f"Spent ${self.spent():.4f}; this call could cost up to ${worst:.4f}, "
                f"which would pass the ${self.settings.hard_cap_usd:.2f} hard cap."
            )
        if projected > self.settings.soft_stop_usd and not self.soft_stop_approved:
            raise SoftStopReached(
                f"Spent ${self.spent():.4f}; this call could pass the "
                f"${self.settings.soft_stop_usd:.2f} soft stop. Ask Shajey before continuing."
            )
        return worst

    def record(self, model: ModelSpec, usage: Usage) -> float:
        cost = actual_cost(model, usage)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        total = self.spent() + cost
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"spent_usd": total}, indent=2))
        tmp.replace(self.path)
        return cost
