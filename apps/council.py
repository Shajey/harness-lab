"""The Council, in the terminal.

Ask a question:
    uv run python apps/council.py ask "Should the harness store memory in SQLite or JSON?"
    uv run python apps/council.py ask "..." --context notes.md --topic memory-store

See what has been decided:
    uv run python apps/council.py decisions
    uv run python apps/council.py decisions --topic memory-store

Offline by default: canned members, no API keys, no cost. Add --live to ask the real
models in config/council.toml. A live run shows the worst-case cost and asks before
sending anything; it needs ANTHROPIC_API_KEY and OPENAI_API_KEY in the environment.
"""

from __future__ import annotations

import argparse
import dataclasses
import re
import sys
from pathlib import Path

from harness.budget import BudgetExceeded, BudgetLedger, SoftStopReached
from harness.clock import SystemClock
from harness.config import CONFIG_DIR, load_config
from harness.council.decisions import DecisionLog
from harness.council.offline import offline_chair, offline_member
from harness.council.render import render_answers, render_brief
from harness.council.round import (
    Seat,
    preflight,
    run_council,
    worst_case_round_cost,
)
from harness.council.settings import load_council
from harness.providers import make_provider
from harness.trace import Trace

ROOT = CONFIG_DIR.parent
STATE_DIR = ROOT / "lab_state"  # git-ignored: decisions and the spend ledger
RUNS_DIR = ROOT / "runs"  # git-ignored: one folder per council with its trace


def main(argv: list[str] | None = None, state_dir: Path = STATE_DIR,
         runs_dir: Path = RUNS_DIR) -> int:
    args = _parser().parse_args(argv)
    clock = SystemClock()
    if args.command == "decisions":
        return show_decisions(args, state_dir, clock)
    return ask(args, state_dir, runs_dir, clock)


def ask(args, state_dir: Path, runs_dir: Path, clock) -> int:
    config = load_config()
    settings = load_council(config)
    if args.no_critique:
        settings = dataclasses.replace(settings, critique=False)

    if args.live:
        unverified = [m.name for m in settings.models_in_use() if not m.prices_verified]
        if unverified:
            print("Refusing to run live: prices are not verified for "
                  f"{', '.join(sorted(set(unverified)))}.\nCheck the provider's pricing page, "
                  "update config/models.toml and set prices_verified = true.")
            return 1
        try:
            seats = [Seat(m.name, m.model, make_provider(m.model)) for m in settings.members]
            chair = Seat("chair", settings.chair, make_provider(settings.chair))
        except Exception as exc:  # usually a missing API key; the SDK message names the variable
            print(f"Could not set up the live models: {type(exc).__name__}: {exc}")
            return 1
    else:
        # Offline: same members and protocol, canned replies, priced as the free fake model.
        fake = config.model_for("offline")
        settings = dataclasses.replace(
            settings,
            members=[dataclasses.replace(m, model=fake) for m in settings.members],
            chair=fake,
        )
        seats = [Seat(m.name, fake, offline_member(m.name, i))
                 for i, m in enumerate(settings.members)]
        chair = Seat("chair", fake, offline_chair())

    context = Path(args.context).read_text(encoding="utf-8") if args.context else ""
    topic = args.topic or _slug(args.question)
    state_dir.mkdir(parents=True, exist_ok=True)
    budget = BudgetLedger(config.budget, state_dir / "budget.json")
    trace = Trace(clock, runs_dir=runs_dir)
    decisions = DecisionLog(state_dir / "decisions.json", trace, clock)

    from harness.council import prompts  # brief preview uses the same builder as the round

    brief = prompts.build_brief(args.question, context,
                                decisions.current(settings.recent_decisions))
    worst = worst_case_round_cost(settings, brief)
    mode = "LIVE" if args.live else "offline (canned members, no cost)"
    print(f"Council [{mode}]  topic: {topic}")
    print(f"Members: {', '.join(f'{s.name} ({s.model.name})' for s in seats)}")
    print(f"Chair: {chair.model.name}   Critique round: {'on' if settings.critique else 'off'}")
    print(f"Earlier decisions in the brief: {len(decisions.current(settings.recent_decisions))}")
    print(f"Worst-case cost of this council: ${worst:.4f}   Spent so far: ${budget.spent():.4f}")

    try:
        preflight(budget, worst)
    except (BudgetExceeded, SoftStopReached) as exc:
        print(f"Not started: {exc}")
        return 1
    if args.live and not args.yes:
        if _input("Send this to the council? [y/N] ").strip().lower() != "y":
            print("Cancelled. Nothing was sent.")
            return 0

    run = run_council(args.question, context, topic, seats, chair, settings, decisions,
                      budget, trace)
    print(render_answers(run))
    print(render_brief(run))

    if run.synthesis is not None and not run.stopped:
        decide(run, decisions)
    print(f"\nTrace: uv run python -m harness.trace {trace.path}")
    print(f"Full council: {trace.path.parent / 'council.json'}")
    return 0


def decide(run, decisions: DecisionLog) -> None:
    """Shajey decides. This is the only place a decision is ever written."""
    options = run.synthesis.options
    print("\nYour decision. Nothing is recorded unless you choose.")
    if options:
        print(f"  1-{len(options)}  choose that option")
    print("  w     write your own decision\n  n     no decision now")
    choice = _input("> ").strip().lower()
    if choice.isdigit() and 1 <= int(choice) <= len(options):
        option = options[int(choice) - 1]
        text, sources = option.title, option.sources
    elif choice == "w":
        text, sources = _input("Decision: ").strip(), []
    else:
        print("No decision recorded.")
        return
    if not text:
        print("No decision recorded.")
        return
    reason = _input("Reason (one line): ").strip()
    entry = decisions.record(run.topic, text, reason, run.council_id, run.question, sources)
    print(f"Recorded under topic '{entry.topic}': {entry.decision}")


def show_decisions(args, state_dir: Path, clock) -> int:
    path = state_dir / "decisions.json"
    if not path.exists():
        print("No decisions yet.")
        return 0
    trace = Trace(clock, runs_dir=state_dir, run_id="reads")  # reading changes nothing
    log = DecisionLog(path, trace, clock)
    entries = log.history(args.topic) if args.topic else log.current()
    if not entries:
        print("No decisions yet." if not args.topic else "No decisions on that topic.")
    for d in entries:
        sources = ", ".join(d.sources) or "Shajey"
        print(f"{d.decided_at[:16]}  {d.topic}: {d.decision}\n"
              f"    reason: {d.reason}\n    from: {sources}   council: {d.council_id}")
    return 0


def _slug(text: str) -> str:
    words = re.findall(r"[a-z0-9]+", text.lower())[:6]
    return "-".join(words) or "untitled"


def _input(prompt: str) -> str:
    try:
        return input(prompt)
    except EOFError:  # piped input ran out: treat as no answer
        return ""


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Convene the council.")
    sub = parser.add_subparsers(dest="command", required=True)
    ask_p = sub.add_parser("ask", help="put a question to the council")
    ask_p.add_argument("question")
    ask_p.add_argument("--context", help="a text or markdown file to include in the brief")
    ask_p.add_argument("--topic", help="decision topic name (default: from the question)")
    ask_p.add_argument("--live", action="store_true", help="ask the real models (costs money)")
    ask_p.add_argument("--yes", action="store_true", help="skip the cost confirmation (live)")
    ask_p.add_argument("--no-critique", action="store_true", help="skip the critique round")
    dec_p = sub.add_parser("decisions", help="show recorded decisions")
    dec_p.add_argument("--topic", help="show the full history of one topic")
    return parser


if __name__ == "__main__":
    sys.exit(main())
