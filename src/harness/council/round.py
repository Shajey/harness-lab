"""One council round: independent answers, anonymous critique, chair synthesis.

    brief ──► every member answers alone          (no one sees anyone else yet)
          ──► every member critiques the others   (by letter: "Member A", never a name)
          ──► the chair writes the synthesis      (by letter, with quotes as evidence)
          ──► the harness maps letters to names and checks every quote
          ──► Shajey decides (the app records it in the decision log)

Why this order: answering alone first stops members anchoring on whoever spoke first.
Letters instead of names stop a model favouring itself or a brand. The harness, not a
model, holds the letter-to-name mapping, so attribution in the final brief comes from
code, and every quote is checked against what that member actually wrote.

This module is a capability built on the shared primitives: every call goes through
calls.call_model (budget and trace), the decision log uses the state boundary, and member
and chair models come from the model catalogue. Nothing here knows any provider's API.
"""

from __future__ import annotations

import hashlib
import json
import random
import string
from dataclasses import asdict, dataclass, field

from harness.budget import (
    CHARS_PER_TOKEN_ESTIMATE,
    BudgetExceeded,
    BudgetLedger,
    SoftStopReached,
    worst_case_cost,
)
from harness.calls import call_model
from harness.config import ModelSpec
from harness.providers.base import Message, ModelRequest, Provider, Text
from harness.trace import Trace

from . import prompts
from .decisions import DecisionLog
from .settings import CouncilSettings
from .synthesis import Synthesis, parse_synthesis


@dataclass(frozen=True)
class Seat:
    """A place at the table: a name Shajey sees, the model behind it, and its adapter."""

    name: str
    model: ModelSpec
    provider: Provider


@dataclass
class CouncilRun:
    council_id: str
    question: str
    topic: str
    brief: str
    labels: dict[str, str]  # "A" -> "Claude"; only the harness and Shajey see this
    answers: dict[str, str] = field(default_factory=dict)  # member name -> answer
    critiques: dict[str, str] = field(default_factory=dict)  # member name -> critique
    synthesis: Synthesis | None = None
    cost_usd: float = 0.0
    stopped: str | None = None  # why the round stopped early, if it did


def worst_case_round_cost(settings: CouncilSettings, brief: str) -> float:
    """The most this round could cost: every answer, critique and synthesis at its token cap.

    Shown to Shajey before anything is sent, and checked against the budget so a round
    never starts if it might not be able to finish.
    """
    def filler(tokens: int) -> str:  # stands in for a reply that uses its full token cap
        return "x" * int(tokens * CHARS_PER_TOKEN_ESTIMATE)

    n = len(settings.members)
    cap = settings.answer_max_tokens
    answer = ModelRequest(prompts.MEMBER_SYSTEM, [_user(brief)], max_tokens=cap)
    total = sum(worst_case_cost(m.model, answer) for m in settings.members)
    if settings.critique:
        others = {chr(65 + i): filler(cap) for i in range(n - 1)}
        critique = ModelRequest(
            prompts.CRITIC_SYSTEM,
            [_user(brief), _assistant(filler(cap)), _user(prompts.critique_prompt(others))],
            max_tokens=cap,
        )
        total += sum(worst_case_cost(m.model, critique) for m in settings.members)
    texts = {chr(65 + i): filler(cap) for i in range(n)}
    chair = ModelRequest(
        prompts.CHAIR_SYSTEM,
        [_user(prompts.chair_prompt(brief, texts, texts if settings.critique else {}))],
        max_tokens=settings.synthesis_max_tokens,
    )
    return total + worst_case_cost(settings.chair, chair)


def preflight(budget: BudgetLedger, worst_case: float) -> None:
    """Refuse to start a round that could cross a budget line before it finishes."""
    spent = budget.spent()
    if spent + worst_case > budget.settings.hard_cap_usd:
        raise BudgetExceeded(
            f"Spent ${spent:.4f}; this council could cost up to ${worst_case:.4f}, which "
            f"would pass the ${budget.settings.hard_cap_usd:.2f} hard cap. Nothing was sent."
        )
    if spent + worst_case > budget.settings.soft_stop_usd and not budget.soft_stop_approved:
        raise SoftStopReached(
            f"Spent ${spent:.4f}; this council could pass the "
            f"${budget.settings.soft_stop_usd:.2f} soft stop. Nothing was sent."
        )


def run_council(
    question: str,
    context: str,
    topic: str,
    seats: list[Seat],
    chair: Seat,
    settings: CouncilSettings,
    decisions: DecisionLog,
    budget: BudgetLedger,
    trace: Trace,
    seed: int | None = None,
) -> CouncilRun:
    brief = prompts.build_brief(question, context, decisions.current(settings.recent_decisions))
    labels = _assign_labels([seat.name for seat in seats], seed)
    run = CouncilRun(trace.run_id, question, topic, brief, labels)
    trace.record(
        "council_started", question=question, topic=topic, chair=chair.model.name,
        members={seat.name: seat.model.name for seat in seats}, critique=settings.critique,
    )
    # The brief's hash lets anyone confirm from the trace that every member saw the same text.
    trace.record("council_brief", brief=brief, sha256=_sha(brief))
    trace.record("council_labels", labels=labels)

    spent_before = budget.spent()
    try:
        _answer_phase(run, seats, settings, budget, trace)
        if settings.critique:
            _critique_phase(run, seats, settings, budget, trace)
        _synthesis_phase(run, chair, settings, budget, trace)
    except (BudgetExceeded, SoftStopReached) as exc:
        run.stopped = str(exc)
        trace.record("council_stopped", reason=type(exc).__name__, detail=str(exc))
    run.cost_usd = budget.spent() - spent_before
    trace.record("council_finished", cost_usd=run.cost_usd, stopped=run.stopped)
    _save(run, trace)
    return run


# --- The three phases -------------------------------------------------------------------


def _answer_phase(run, seats, settings, budget, trace) -> None:
    trace.record("council_phase", phase="answers")
    for seat in seats:
        request = ModelRequest(
            prompts.MEMBER_SYSTEM, [_user(run.brief)], max_tokens=settings.answer_max_tokens
        )
        response = call_model(seat.provider, seat.model, request, trace, budget,
                              purpose=f"answer: {seat.name}")
        run.answers[seat.name] = response.text()


def _critique_phase(run, seats, settings, budget, trace) -> None:
    trace.record("council_phase", phase="critiques")
    for seat in seats:
        others = {
            label: run.answers[name] for label, name in run.labels.items() if name != seat.name
        }
        request = ModelRequest(
            prompts.CRITIC_SYSTEM,
            [_user(run.brief), _assistant(run.answers[seat.name]),
             _user(prompts.critique_prompt(others))],
            max_tokens=settings.answer_max_tokens,
        )
        response = call_model(seat.provider, seat.model, request, trace, budget,
                              purpose=f"critique: {seat.name}")
        run.critiques[seat.name] = response.text()


def _synthesis_phase(run, chair, settings, budget, trace) -> None:
    trace.record("council_phase", phase="synthesis")
    by_label = {label: run.answers[name] for label, name in run.labels.items()}
    critiques = {
        label: run.critiques[name] for label, name in run.labels.items() if name in run.critiques
    }
    request = ModelRequest(
        prompts.CHAIR_SYSTEM, [_user(prompts.chair_prompt(run.brief, by_label, critiques))],
        max_tokens=settings.synthesis_max_tokens,
    )
    response = call_model(chair.provider, chair.model, request, trace, budget,
                          purpose="synthesis: chair")
    member_texts = {
        name: run.answers[name] + "\n" + run.critiques.get(name, "") for name in run.answers
    }
    run.synthesis = parse_synthesis(response.text(), run.labels, member_texts)
    checks = run.synthesis.quote_checks()
    trace.record(
        "synthesis_checked",
        parse_error=run.synthesis.parse_error,
        quotes_total=len(checks),
        quotes_verified=sum(c.verified for c in checks),
        unverified=[asdict(c) for c in checks if not c.verified],
        unknown_labels=run.synthesis.unknown_labels,
    )


# --- Helpers ------------------------------------------------------------------------------


def _assign_labels(names: list[str], seed: int | None) -> dict[str, str]:
    """Shuffle, then letter. A random order means "Member A" is not always the same
    provider, so a pattern in the letters cannot leak who is who across councils."""
    shuffled = list(names)
    random.Random(seed).shuffle(shuffled)
    return {string.ascii_uppercase[i]: name for i, name in enumerate(shuffled)}


def _user(text: str) -> Message:
    return Message(role="user", content=[Text(text)])


def _assistant(text: str) -> Message:
    return Message(role="assistant", content=[Text(text)])


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def _save(run: CouncilRun, trace: Trace) -> None:
    """Keep the whole council next to its trace, for the decision brief and later review."""
    path = trace.path.parent / "council.json"
    path.write_text(json.dumps(asdict(run), indent=2, default=str), encoding="utf-8")
