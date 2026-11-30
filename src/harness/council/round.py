"""One council round: independent answers, anonymous critique, attributed synthesis.

How it is built on shared harness parts (ADR-0006): every model call in the round is an
ordinary kernel turn (`run_turn`) with a fresh conversation and no tools. So each call
automatically goes through the budget ledger and lands in the trace, exactly like any
other turn. The Council adds only the choreography: who is asked what, in which order,
and what they are allowed to see.

    Round 1, answer:    each member gets the same brief, alone. No member sees another.
    Round 2, critique:  each member sees the others' answers, labelled "Member A", ...
                        (anonymous, so ideas are judged rather than authors).
    Round 3, synthesis: the chair sees everything, also by letter only, and replies with a
                        structured brief in which every point cites letters and quotes.
    Provenance:         the harness, not a model, puts the names back and checks every
                        quote word for word against what that member wrote.

The letters are shuffled for every council, so "Member A" is not always the same model.

Nothing in a round acts on the world. The output is advice; Shajey decides afterwards.
"""

from __future__ import annotations

import hashlib
import json
import random
import string
from dataclasses import asdict, dataclass, field
from pathlib import Path

from harness.budget import BudgetLedger, estimate_input_tokens
from harness.config import ModelSpec
from harness.kernel import Conversation, run_turn
from harness.providers.base import Message, ModelRequest, Provider, Text
from harness.trace import Trace, read_trace

from . import prompts
from .render import render_brief
from .synthesis import Synthesis, parse_synthesis


@dataclass(frozen=True)
class Member:
    """A seat at the council. Today every member is reached through a provider adapter
    (an API). Later kinds of member (an app through MCP, an agent CLI) will fit the same
    shape: something that takes text and returns text."""

    name: str  # what Shajey sees, e.g. "Claude"
    model: ModelSpec
    provider: Provider


class CouncilStopped(RuntimeError):
    """The budget ledger refused a call, so the round stopped part-way."""


@dataclass
class CouncilResult:
    council_id: str
    question: str
    brief: str
    chair: str
    answers: dict[str, str] = field(default_factory=dict)  # member name -> answer
    critiques: dict[str, str] = field(default_factory=dict)  # member name -> critique
    # For each critic, which letter stood for which member. Kept for the record and the
    # trace; never shown to the critic.
    labels: dict[str, dict[str, str]] = field(default_factory=dict)
    letters: dict[str, str] = field(default_factory=dict)  # "A" -> member name, this council
    synthesis: str = ""  # the chair's reply exactly as written
    structured: Synthesis | None = None  # the same, parsed, with names and quote checks
    cost_usd: float | None = None


def convene(
    council_id: str,
    question: str,
    context: str,
    members: list[Member],
    chair: Member,
    trace: Trace,
    earlier_decisions: str = "",
    budget: BudgetLedger | None = None,
    max_tokens: int | None = None,
    rng: random.Random | None = None,
) -> CouncilResult:
    if len(members) < 2:
        raise ValueError("A council needs at least two members")
    brief = prompts.member_brief(question, context, earlier_decisions)
    result = CouncilResult(council_id, question, brief, chair.name)
    trace.record(
        "council_started", council_id=council_id, members=[m.name for m in members],
        chair=chair.name,
        # The fingerprint proves every member got the identical brief.
        brief_sha=hashlib.sha256(brief.encode()).hexdigest()[:12], brief_chars=len(brief),
    )

    # Round 1: independent answers. Each call starts a fresh conversation, so a member
    # cannot see anything but the brief.
    for member in members:
        result.answers[member.name] = _ask(member, prompts.MEMBER_SYSTEM, brief, "answer",
                                           trace, budget, max_tokens)

    # One secret key per council: which letter stands for which member. Shuffled so a
    # letter carries no hint across councils. Recorded in the trace, never sent to a model.
    shuffled = list(members)
    (rng or random.SystemRandom()).shuffle(shuffled)
    result.letters = {string.ascii_uppercase[i]: m.name for i, m in enumerate(shuffled)}
    letter_of = {name: letter for letter, name in result.letters.items()}
    trace.record("council_letters", letters=result.letters)

    # Round 2: anonymous critique. Each critic sees the others under the council's letters.
    for critic in members:
        others = {letter_of[m.name]: result.answers[m.name] for m in members if m is not critic}
        result.labels[critic.name] = {f"Member {k}": result.letters[k] for k in sorted(others)}
        trace.record("council_labels", critic=critic.name, labels=result.labels[critic.name])
        request = prompts.critique_request(brief, result.answers[critic.name], others)
        result.critiques[critic.name] = _ask(critic, prompts.CRITIC_SYSTEM, request,
                                             "critique", trace, budget, max_tokens)

    # Round 3: synthesis by the chair, from letters only.
    request = prompts.chair_request(
        brief,
        {letter_of[name]: text for name, text in result.answers.items()},
        {letter_of[name]: text for name, text in result.critiques.items()},
    )
    result.synthesis = _ask(chair, prompts.CHAIR_SYSTEM, request, "synthesis", trace, budget,
                            max_tokens)

    # Provenance: names back on, every quote checked against its member's own words.
    member_texts = {m.name: result.answers[m.name] + "\n" + result.critiques[m.name]
                    for m in members}
    result.structured = parse_synthesis(result.synthesis, result.letters, member_texts)
    found, given = result.structured.provenance()
    trace.record("provenance_checked", quotes_found=found, quotes_given=given,
                 unknown_letters=result.structured.unknown_labels,
                 parse_error=result.structured.parse_error)

    result.cost_usd = _round_cost(trace) if budget is not None else None
    trace.record("council_finished", council_id=council_id, cost_usd=result.cost_usd)
    return result


def _ask(member: Member, system: str, text: str, stage: str, trace: Trace,
         budget: BudgetLedger | None, max_tokens: int | None = None) -> str:
    """One kernel turn for one member: fresh conversation, no tools, budget-checked."""
    trace.record("council_step", stage=stage, member=member.name, model=member.model.name)
    turn = run_turn(
        Conversation(), text, member.provider, [], trace, system,
        budget=budget, model=member.model if budget is not None else None,
        max_tokens=max_tokens,
    )
    if turn.reason.startswith("budget"):
        raise CouncilStopped(f"{stage} by {member.name}: {turn.text}")
    # A real model can decline, or run out of room. Say so plainly in the transcript
    # instead of passing on a blank or half answer as if it were complete.
    if turn.reason == "refusal" or not turn.text.strip():
        trace.record("council_member_declined", stage=stage, member=member.name,
                     reason=turn.reason)
        return f"({member.name} declined to answer this {stage}.)"
    if turn.reason == "max_tokens":
        return turn.text + f"\n\n({member.name}'s {stage} was cut off at the length limit.)"
    return turn.text


def worst_case_round_cost(brief: str, members: list[Member], chair: Member,
                          max_tokens: int) -> float:
    """The most a round could cost, worked out before anything is sent.

    It assumes every reply uses all of `max_tokens`, and that each later prompt carries
    every earlier reply in full. Real rounds cost far less; this number is the ceiling
    Shajey agrees to when saying yes to a live run. (The ledger still checks each call
    on its own as well.)
    """
    brief_tokens = estimate_input_tokens(
        ModelRequest(system="", messages=[Message("user", [Text(brief)])])
    )
    prompt_overhead = 2_000  # the system prompt and the wrapping around quoted answers

    def call_cost(model: ModelSpec, input_tokens: int) -> float:
        return (input_tokens * model.input_per_mtok
                + max_tokens * model.output_per_mtok) / 1_000_000

    n = len(members)
    total = 0.0
    for member in members:
        total += call_cost(member.model, brief_tokens + prompt_overhead)  # answer
        total += call_cost(member.model, brief_tokens + prompt_overhead
                           + n * max_tokens)  # critique: sees every answer
    total += call_cost(chair.model, brief_tokens + prompt_overhead
                       + 2 * n * max_tokens)  # synthesis: sees answers and critiques
    return total


def _round_cost(trace: Trace) -> float:
    return sum(
        e["data"].get("cost_usd") or 0.0
        for e in read_trace(trace.path) if e["type"] == "model_response"
    )


def save(result: CouncilResult, folder: Path) -> tuple[Path, Path]:
    """Write the decision brief and the full transcript next to the trace."""
    folder.mkdir(parents=True, exist_ok=True)
    brief_path = folder / "brief.md"
    brief_path.write_text(render_brief(result))
    # The same brief as data, for the browser view and for graders.
    (folder / "brief.json").write_text(json.dumps(as_data(result), indent=2))
    transcript_path = folder / "transcript.md"
    parts = [f"# Council {result.council_id}: full transcript", result.brief]
    for name, text in result.answers.items():
        parts.append(f"## Round 1: {name}'s answer\n\n{text}")
    for name, text in result.critiques.items():
        seen = ", ".join(f"{label} = {who}" for label, who in result.labels[name].items())
        parts.append(f"## Round 2: {name}'s critique (saw {seen})\n\n{text}")
    key = ", ".join(f"Member {k} = {v}" for k, v in result.letters.items())
    parts.append(f"## Round 3: synthesis by {result.chair} (letters: {key})\n\n"
                 f"{result.synthesis}")
    transcript_path.write_text("\n\n".join(parts) + "\n")
    return brief_path, transcript_path


def as_data(result: CouncilResult) -> dict:
    """Everything about a council as plain data (JSON-ready)."""
    data = {k: v for k, v in asdict(result).items() if k != "structured"}
    data["structured"] = asdict(result.structured) if result.structured else None
    if result.structured:
        found, given = result.structured.provenance()
        data["provenance"] = {"quotes_found": found, "quotes_given": given}
    return data
