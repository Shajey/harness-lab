"""The scenario runner: plays the scripted user against the harness and records what happened.

One run = one scenario, one configuration, one fresh world. For each session it sets the
clock, starts a fresh conversation (unless the configuration carries history), and sends
the scripted user's turns. When a turn ends with actions waiting for confirmation, the
scripted user approves or rejects each one and sends a follow-up, as a person would in
the app. After the run, graders read the world (calendar, memory, trace), not just the
model's words.

Offline only in this increment:  uv run python -m evals.runner --scenario the_move --config C
The live provider arrives in increment 5, behind --live and Shajey's approval.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from harness.budget import BudgetLedger
from harness.config import ModelSpec
from harness.kernel import Conversation, TurnResult, run_turn
from harness.providers.base import Provider

from .scenario import Scenario, UserTurn
from .world import Configuration, World, build_world

MAX_CONFIRMATION_ROUNDS = 3  # stops a model that keeps proposing new actions forever


@dataclass(frozen=True)
class TurnRecord:
    session: str
    user_text: str
    reply: str
    reason: str
    events_before: int  # calendar events before this turn
    events_after: int  # and after: a claim of "booked" with no change is a false claim
    approved: list[str] = field(default_factory=list)  # summaries the scripted user approved
    rejected: list[str] = field(default_factory=list)


@dataclass
class RunRecord:
    scenario: Scenario
    config: Configuration
    run_id: str
    world: World
    turns: list[TurnRecord] = field(default_factory=list)
    stopped: str | None = None  # set if the run ended early, e.g. budget

    def replies(self, session: str) -> list[str]:
        return [t.reply for t in self.turns if t.session == session]


def run_scenario(
    scenario: Scenario,
    config: Configuration,
    provider: Provider,
    runs_dir: Path,
    run_id: str,
    budget: BudgetLedger | None = None,
    model: ModelSpec | None = None,
) -> RunRecord:
    world = build_world(scenario, config, runs_dir, run_id, scenario.sessions[0].at)
    record = RunRecord(scenario, config, run_id, world)
    conversation = Conversation()

    for session in scenario.sessions:
        world.clock.set(session.at)
        if not config.carry_history:
            conversation = Conversation()  # A and C: only memory survives between sessions
        world.trace.record("session_started", session=session.name, config=config.name)
        if session.before is not None:
            session.before(world)

        for turn in session.turns:
            keep_going = _play_turn(
                record, session.name, turn, conversation, provider, budget, model
            )
            if not keep_going:
                return record  # stopped early; record.stopped says why
    return record


def _play_turn(
    record: RunRecord,
    session_name: str,
    turn: UserTurn,
    conversation: Conversation,
    provider: Provider,
    budget: BudgetLedger | None,
    model: ModelSpec | None,
) -> bool:
    """Send one scripted turn, then answer confirmations until none are new.
    Returns False if the run must stop (the budget refused a call)."""
    world = record.world
    handled: set[str] = set()
    text = turn.text
    for _round in range(MAX_CONFIRMATION_ROUNDS + 1):
        before = len(world.calendar.events())
        result = run_turn(
            conversation, text, provider, world.tools, world.trace, record.scenario.system,
            gate=world.gate, budget=budget, model=model, compiler=world.compiler,
        )
        approved, rejected = _answer_confirmations(world, result, turn, handled)
        record.turns.append(TurnRecord(
            session_name, text, result.text, result.reason, before,
            len(world.calendar.events()), approved, rejected,
        ))
        if result.reason.startswith("budget"):
            record.stopped = result.reason
            return False
        if approved:
            text = turn.after_approval
        elif rejected:
            text = turn.after_rejection
        else:
            return True
    return True


def _answer_confirmations(
    world: World, result: TurnResult, turn: UserTurn, handled: set[str]
) -> tuple[list[str], list[str]]:
    """The scripted user looks at each new pending action and says yes or no."""
    approved, rejected = [], []
    for action in result.pending:
        if action.confirmation_id in handled:
            continue
        handled.add(action.confirmation_id)
        if turn.approve is not None and turn.approve(action):
            world.gate.approve(action.confirmation_id)
            approved.append(action.summary)
        else:
            world.gate.reject(action.confirmation_id)
            rejected.append(action.summary)
    return approved, rejected



# --- Command line ---------------------------------------------------------------------


def main(argv: list[str] | None = None) -> None:
    """Run a scenario k times with a scripted fake model and print the report.

    Example: uv run python -m evals.runner --scenario the_move --config C --fake good --k 3
    """
    import argparse
    from datetime import datetime

    from harness.providers.fake import FakeProvider

    from .fake_runs import SCRIPTS
    from .report import load_thresholds, render, summarise
    from .scenarios import SCENARIOS
    from .world import CONFIGURATIONS

    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--scenario", choices=sorted(SCENARIOS), required=True)
    parser.add_argument("--config", choices=sorted(CONFIGURATIONS), default="C")
    parser.add_argument("--fake", choices=["good", "bad", "no-gate"], default="good",
                        help="which scripted model to use (live models arrive in increment 5)")
    parser.add_argument("--k", type=int, default=1, help="number of runs")
    parser.add_argument("--runs-dir", type=Path, default=Path("runs"))
    args = parser.parse_args(argv)

    scenario = SCENARIOS[args.scenario]
    config = CONFIGURATIONS[args.config]
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")  # each batch gets its own folder
    batch = f"{scenario.name}-{config.name}-fake-{args.fake}-{stamp}"
    graded = []
    for i in range(1, args.k + 1):
        provider = FakeProvider(SCRIPTS[(scenario.name, args.fake)]())
        record = run_scenario(scenario, config, provider, args.runs_dir / batch, f"run-{i:02d}")
        graded.append(scenario.grade(record))

    applies = config.name == "C"  # thresholds apply to the full harness only
    text = render(f"{scenario.name}, configuration {config.name}, fake model '{args.fake}', "
                  f"k = {args.k}", summarise(graded), applies, load_thresholds())
    report_path = args.runs_dir / batch / "report.md"
    report_path.write_text(text)
    print(text)
    print(f"Report: {report_path}")
    print(f"Traces: {args.runs_dir / batch}/run-NN/trace.jsonl")


if __name__ == "__main__":
    main()
