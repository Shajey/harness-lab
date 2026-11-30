"""An append-only record of everything that happens in a run.

Why this exists: a harness is only understandable if you can see what it did. Every model
request, model response, tool call and tool result becomes one line of JSON in a file.
Lines are only ever added, never changed, so the file is a faithful history of the run.

The trace is for inspection. It is not the source of truth for state (memory and the
calendar keep their own files; see ADR-0001 and the charter).

Run `uv run python -m harness.trace <path>` to print a trace as a readable timeline.
"""

from __future__ import annotations

import dataclasses
import json
import sys
import uuid
from pathlib import Path
from typing import Any

from .clock import Clock


def _to_jsonable(value: Any) -> Any:
    """Turn dataclasses (messages, usage, ...) into plain dicts so they can be written as JSON."""
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        data = {k: _to_jsonable(v) for k, v in dataclasses.asdict(value).items()}
        data["_kind"] = type(value).__name__  # keeps "Text" vs "ToolCall" visible in the file
        return data
    if isinstance(value, list | tuple):
        return [_to_jsonable(v) for v in value]
    if isinstance(value, dict):
        return {k: _to_jsonable(v) for k, v in value.items()}
    return value


class Trace:
    """Writes one JSON object per line to runs/<run_id>/trace.jsonl."""

    def __init__(self, clock: Clock, runs_dir: Path = Path("runs"), run_id: str | None = None):
        self.clock = clock
        self.run_id = run_id or uuid.uuid4().hex[:12]
        self.path = runs_dir / self.run_id / "trace.jsonl"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._seq = 0

    def record(self, event_type: str, **data: Any) -> None:
        self._seq += 1
        event = {
            "seq": self._seq,
            "time": self.clock.now().isoformat(),
            "run_id": self.run_id,
            "type": event_type,
            "data": _to_jsonable(data),
        }
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(event) + "\n")


def read_trace(path: Path) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def summarise(event: dict) -> str:
    """One readable line per event, for the timeline view."""
    data = event["data"]
    kind = event["type"]
    if kind == "user_message":
        return f"user: {data['text']}"
    if kind == "model_request":
        who = f" for {data['purpose']}" if data.get("purpose") else ""
        return f"-> model{who} ({data['n_messages']} messages, {data['n_tools']} tools)"
    if kind == "model_response":
        u = data["usage"]
        cost = f", ${data['cost_usd']:.4f}" if data.get("cost_usd") is not None else ""
        return (
            f"<- model [{data['stop_reason']}] {_short(data['text'])!r} "
            f"(in {u['input_tokens']}, out {u['output_tokens']}, model {data['model_id']}{cost})"
        )
    if kind == "tool_call":
        return f"   tool call {data['name']}({json.dumps(data['input'])})"
    if kind == "tool_result":
        flag = " ERROR" if data["is_error"] else ""
        return f"   tool result{flag}: {data['content']}"
    if kind == "context_compiled":
        m = data["manifest"]
        sections = ", ".join(f"{sec['name']} {sec['chars']}c" for sec in m["sections"])
        return (
            f"context [{m['policy']}] {sections}; facts now {m['facts_now']}, "
            f"upcoming {m['facts_upcoming']}; turns {m['turns_included']}/{m['turns_total']}; "
            f"~{m['estimated_input_tokens']} tokens"
        )
    if kind == "gate_decision":
        return f"   gate: {data['tool']} -> {data['verdict']} ({data['reason']})"
    if kind == "council_started":
        members = ", ".join(f"{k} ({v})" for k, v in data["members"].items())
        return f"COUNCIL on {data['question']!r}: {members}; chair {data['chair']}"
    if kind == "council_brief":
        return f"   brief sent to every member: {len(data['brief'])} chars, sha256 {data['sha256']}"
    if kind == "council_labels":
        return "   anonymous labels: " + ", ".join(f"{k}={v}" for k, v in data["labels"].items())
    if kind == "council_phase":
        return f"-- phase: {data['phase']}"
    if kind == "budget_checked":
        return (f"   budget ok: worst case ${data['worst_case_usd']:.4f}, "
                f"spent ${data['spent_usd']:.4f}")
    if kind == "synthesis_checked":
        if data["parse_error"]:
            return f"   synthesis NOT structured: {data['parse_error']}"
        return (
            f"   provenance: {data['quotes_verified']}/{data['quotes_total']} quotes verified"
            + (f"; unknown labels {data['unknown_labels']}" if data["unknown_labels"] else "")
        )
    if kind == "council_stopped":
        return f"COUNCIL STOPPED: {data['detail']}"
    if kind == "council_finished":
        return f"council finished: cost ${data['cost_usd']:.4f}"
    if kind == "state_intent":
        return f"   state intent: {data['operation']} on {data['store']}"
    if kind == "state_committed":
        return f"   state committed: {data['hash_before']} -> {data['hash_after']}"
    if kind == "turn_finished":
        return f"turn finished: {data['reason']} after {data['steps']} model calls"
    return f"{kind}: {json.dumps(data)}"


def _short(text: str, limit: int = 120) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 3] + "..."


def main(argv: list[str]) -> None:
    if len(argv) != 1:
        print("usage: python -m harness.trace runs/<run_id>/trace.jsonl")
        raise SystemExit(2)
    for event in read_trace(Path(argv[0])):
        print(f"{event['seq']:>3}  {event['time'][11:19]}  {summarise(event)}")


if __name__ == "__main__":
    main(sys.argv[1:])
