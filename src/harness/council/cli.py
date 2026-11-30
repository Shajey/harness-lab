"""The `council` command: convene a council, decide, and look back.

    uv run council ask "Should memory be stored in SQLite or JSON?" [--context notes.md]
    uv run council show <council_id> [--full]
    uv run council decide <council_id> "Use JSON for now" --reason "One user, easy to read"
    uv run council log

Offline by default: members are stand-ins and nothing costs money. With `--live` the
members are the real models named in config/harness.toml, reached through their APIs.
A live run shows its worst-case cost and asks for a yes before anything is sent, and
every call goes through the budget ledger.

Where things are kept:
    runs/council/<council_id>/  brief.md, transcript.md and trace.jsonl for each council
    data/council/decisions.json the decision log (both folders are ignored by git)
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import tempfile
from datetime import datetime
from pathlib import Path

from harness.budget import BudgetLedger
from harness.clock import SystemClock
from harness.config import load_config
from harness.providers import make_provider
from harness.trace import Trace

from . import prompts
from .decisions import DecisionLog
from .round import CouncilStopped, Member, convene, save, worst_case_round_cost
from .standins import standin_chair, standin_member

RUNS_DIR = Path("runs/council")
DECISIONS_PATH = Path("data/council/decisions.json")
LEDGER_PATH = Path("data/budget/ledger.json")  # spend so far, across every live run

# Which environment variable each provider's SDK reads its key from. The harness only
# checks that the variable is set; it never reads, prints or stores the value.
KEY_VARIABLES = {"anthropic": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY"}

# Patterns that suggest a context file holds a secret. Briefs go to external providers,
# so such a file is refused unless Shajey explicitly overrides (CLAUDE.md hard rule).
SECRET_PATTERNS = re.compile(
    r"(api[_-]?key|secret|password|BEGIN [A-Z ]*PRIVATE KEY|sk-[A-Za-z0-9]{16,}|"
    r"ghp_[A-Za-z0-9]{20,})", re.IGNORECASE
)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="council", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    ask = sub.add_parser("ask", help="convene a council on a question")
    ask.add_argument("question")
    ask.add_argument("--context", type=Path, action="append", default=[],
                     help="a file to include in the brief (repeatable)")
    ask.add_argument("--allow-sensitive", action="store_true",
                     help="include context files even if they look like they hold secrets")
    ask.add_argument("--live", action="store_true",
                     help="real members through their APIs (costs money; asks first)")

    show = sub.add_parser("show", help="print a council's decision brief")
    show.add_argument("council_id")
    show.add_argument("--full", action="store_true", help="the full transcript instead")

    decide = sub.add_parser("decide", help="record your decision on a council")
    decide.add_argument("council_id", help='a council id, or "none" if decided without one')
    decide.add_argument("decision")
    decide.add_argument("--reason", required=True)
    decide.add_argument("--revises", help="the decision id this one replaces, e.g. D2")

    sub.add_parser("log", help="list decisions, current and revised")

    args = parser.parse_args(argv)
    {"ask": cmd_ask, "show": cmd_show, "decide": cmd_decide, "log": cmd_log}[args.command](args)


def cmd_ask(args: argparse.Namespace) -> None:
    context = read_context(args.context, args.allow_sensitive)
    council_id = make_council_id(args.question)
    clock = SystemClock()
    config = load_config()
    settings = config.council
    log_text = _decisions_text()

    budget = None
    if args.live:
        members, chair = live_seats(config)
        budget = BudgetLedger(config.budget, LEDGER_PATH)
        brief = prompts.member_brief(args.question, context, log_text)
        if not confirm_live_run(brief, members, chair, settings.max_tokens, budget):
            sys.exit("Not sent. Nothing was spent.")
        mode = "live"
    else:
        members, chair = standin_seats(config)
        mode = "stand-in members, offline, no cost"

    trace = Trace(clock, runs_dir=RUNS_DIR, run_id=council_id)
    print(f"Convening council {council_id} "
          f"({', '.join(m.name for m in members)}; {mode}).")
    try:
        result = convene(council_id, args.question, context, members, chair, trace,
                         earlier_decisions=log_text, budget=budget,
                         max_tokens=settings.max_tokens if args.live else None)
    except CouncilStopped as exc:
        sys.exit(f"The council stopped part-way: {exc}\nTrace: {trace.path}")
    brief_path, transcript_path = save(result, trace.path.parent)
    print()
    print(brief_path.read_text())
    if budget is not None:
        print(f"This council cost ${result.cost_usd:.4f}. "
              f"Spent so far: ${budget.spent():.4f} of ${config.budget.hard_cap_usd:.2f}.")
    print(f"Brief:      {brief_path}")
    print(f"Transcript: {transcript_path}")
    print(f"Trace:      uv run python -m harness.trace {trace.path}")
    print(f'Decide:     uv run council decide {council_id} "your decision" --reason "why"')


def standin_seats(config) -> tuple[list[Member], Member]:
    """Offline seats: the same names as the real council, answered by scripted stand-ins."""
    seats = config.council.members
    offline_spec = config.models["fake"]
    members = [Member(seat.name, offline_spec, standin_member(i, seat.name))
               for i, seat in enumerate(seats)]
    chair = Member(f"Chair ({config.council.chair})", offline_spec,
                   standin_chair([seat.name for seat in seats]))
    return members, chair


def live_seats(config) -> tuple[list[Member], Member]:
    """Real seats from config. Refuses, before anything is built, if a key is missing."""
    seats = config.council.members
    specs = [config.models[seat.model] for seat in seats] + [config.models[config.council.chair]]
    needed = {KEY_VARIABLES[spec.provider] for spec in specs if spec.provider in KEY_VARIABLES}
    missing = sorted(name for name in needed if not os.environ.get(name))
    if missing:
        sys.exit(f"Missing {', '.join(missing)} in this terminal. Set it as lab note 006 "
                 "shows, then run again. Nothing was sent.")
    members = [Member(seat.name, spec, make_provider(spec, live=True))
               for seat, spec in zip(seats, specs, strict=False)]
    chair_spec = specs[-1]
    chair = Member(f"Chair ({chair_spec.name})", chair_spec,
                   make_provider(chair_spec, live=True))
    return members, chair


def confirm_live_run(brief: str, members: list[Member], chair: Member, max_tokens: int,
                     budget: BudgetLedger, answer=input) -> bool:
    """Show what a live run could cost and ask Shajey for a yes. Default is no."""
    worst = worst_case_round_cost(brief, members, chair, max_tokens)
    who = ", ".join(f"{m.name} ({m.model.model_id})" for m in members)
    print(f"Live council: {who}; chair {chair.model.model_id}.")
    print(f"The brief is {len(brief):,} characters and goes to each provider.")
    print(f"Worst case for this round: ${worst:.2f} (a typical round costs much less).")
    print(f"Spent so far: ${budget.spent():.4f}. Hard cap: ${budget.settings.hard_cap_usd:.2f}.")
    return answer("Send it? [y/N] ").strip().lower() in ("y", "yes")


def _decisions_text() -> str:
    """Current decisions as text for the brief, read without leaving a trace behind."""
    if not DECISIONS_PATH.exists():
        return ""
    with tempfile.TemporaryDirectory() as scratch:
        log = DecisionLog(DECISIONS_PATH, Trace(SystemClock(), runs_dir=Path(scratch)),
                          SystemClock())
        return log.as_text()


def cmd_show(args: argparse.Namespace) -> None:
    folder = RUNS_DIR / args.council_id
    path = folder / ("transcript.md" if args.full else "brief.md")
    if not path.exists():
        sys.exit(f"No council {args.council_id!r} in {RUNS_DIR}")
    print(path.read_text())


def cmd_decide(args: argparse.Namespace) -> None:
    question = ""
    if args.council_id != "none":
        transcript = RUNS_DIR / args.council_id / "transcript.md"
        if not transcript.exists():
            sys.exit(f"No council {args.council_id!r} in {RUNS_DIR}")
        question = _question_from(transcript.read_text())
    clock = SystemClock()
    trace = Trace(clock, runs_dir=RUNS_DIR,
                  run_id=f"decision-{datetime.now():%Y%m%d-%H%M%S}")
    log = DecisionLog(DECISIONS_PATH, trace, clock)
    decision = log.record("" if args.council_id == "none" else args.council_id, question,
                          args.decision, args.reason, revises=args.revises)
    print(f"Recorded {decision.decision_id}: {decision.decision}")
    if decision.revises:
        print(f"It replaces {decision.revises}, which stays in the log as history.")
    print("Future councils will see this decision in their brief.")


def cmd_log(args: argparse.Namespace) -> None:
    if not DECISIONS_PATH.exists():
        print("No decisions yet.")
        return
    # Reading changes nothing, so its trace goes to a throwaway folder.
    with tempfile.TemporaryDirectory() as scratch:
        log = DecisionLog(DECISIONS_PATH, Trace(SystemClock(), runs_dir=Path(scratch)),
                          SystemClock())
        decisions, current_ids = log.all(), {d.decision_id for d in log.current()}
    _print_log(decisions, current_ids)


def _print_log(decisions: list, current: set[str]) -> None:
    for d in decisions:
        status = "current" if d.decision_id in current else "revised"
        revises = f" (revises {d.revises})" if d.revises else ""
        print(f"{d.decision_id} [{status}] {d.decided_at}{revises}\n"
              f"   Q: {d.question or '-'}\n   Decision: {d.decision}\n   Why: {d.reason}"
              f"\n   Council: {d.council_id or '-'}")


# --- Helpers --------------------------------------------------------------------------


def read_context(paths: list[Path], allow_sensitive: bool) -> str:
    parts = []
    for path in paths:
        text = path.read_text()
        if SECRET_PATTERNS.search(text) and not allow_sensitive:
            sys.exit(f"{path} looks like it may contain a secret, and briefs go to external "
                     "providers. Remove it, or rerun with --allow-sensitive if you are sure.")
        parts.append(f"## {path.name}\n{text}")
    return "\n\n".join(parts)


def make_council_id(question: str) -> str:
    slug = "-".join(re.findall(r"[a-z0-9]+", question.lower())[:5]) or "council"
    return f"{datetime.now():%Y%m%d-%H%M%S}-{slug}"


def _question_from(transcript: str) -> str:
    match = re.search(r"# Question from Shajey\n(.+)", transcript)
    return match.group(1).strip() if match else ""


if __name__ == "__main__":
    main()
