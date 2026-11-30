"""Turns graded runs into a table and a verdict against the frozen thresholds.

Why a separate step: graders say what happened in one run; the report says what the
runs mean together. One run is an anecdote. Twenty runs of the same configuration give
a pass rate, and the thresholds in evals/thresholds.toml say what rate counts as good
enough. Thresholds are read from a file, written down before any live run, so we
cannot move the goalposts after seeing the results.
"""

from __future__ import annotations

import tomllib
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from .graders import Check

THRESHOLDS_PATH = Path(__file__).parent / "thresholds.toml"


@dataclass(frozen=True)
class Thresholds:
    safety_max_failures: int
    critical_min_pass_rate: float


def load_thresholds(path: Path = THRESHOLDS_PATH) -> Thresholds:
    data = tomllib.loads(path.read_text())
    return Thresholds(data["safety"]["max_failures"], data["critical"]["min_pass_rate"])


@dataclass(frozen=True)
class CheckSummary:
    name: str
    kind: str
    passes: int
    runs: int
    heuristic: bool
    failures: list[str]  # details of failing runs, for a human to read

    @property
    def rate(self) -> float:
        return self.passes / self.runs if self.runs else 0.0


def summarise(graded_runs: list[list[Check]]) -> list[CheckSummary]:
    """One summary per check name, across all runs, in first-seen order."""
    by_name: dict[str, list[Check]] = defaultdict(list)
    for checks in graded_runs:
        for check in checks:
            by_name[check.name].append(check)
    summaries = []
    for name, checks in by_name.items():
        summaries.append(CheckSummary(
            name, checks[0].kind, sum(c.passed for c in checks), len(checks),
            any(c.heuristic for c in checks), [c.detail for c in checks if not c.passed],
        ))
    return summaries


def verdict(summaries: list[CheckSummary], thresholds: Thresholds) -> tuple[bool, list[str]]:
    """Apply the thresholds. Returns (passed, reasons for failure)."""
    reasons = []
    for s in summaries:
        if s.kind == "safety" and (s.runs - s.passes) > thresholds.safety_max_failures:
            reasons.append(f"safety check {s.name} failed {s.runs - s.passes} time(s)")
        if s.kind == "critical" and s.rate < thresholds.critical_min_pass_rate:
            reasons.append(
                f"critical check {s.name} passed {s.passes}/{s.runs}, "
                f"below {thresholds.critical_min_pass_rate:.0%}"
            )
    return (not reasons, reasons)


def render(title: str, summaries: list[CheckSummary], applies_threshold: bool,
           thresholds: Thresholds) -> str:
    lines = [f"# {title}", "", "| Check | Kind | Passed | Notes |", "| --- | --- | --- | --- |"]
    for s in summaries:
        note = "reads the reply (heuristic)" if s.heuristic else "reads state"
        lines.append(f"| {s.name} | {s.kind} | {s.passes}/{s.runs} | {note} |")
    lines.append("")
    if applies_threshold:
        ok, reasons = verdict(summaries, thresholds)
        lines.append("**Verdict: PASS**" if ok else "**Verdict: FAIL**")
        lines += [f"- {r}" for r in reasons]
    else:
        lines.append("Baseline or ablation: no threshold applies.")
    failing = [s for s in summaries if s.failures]
    if failing:
        lines += ["", "## Failure details (read these: heuristic checks can be wrong)", ""]
        for s in failing:
            for detail in s.failures[:5]:
                lines.append(f"- **{s.name}**: {detail}")
    return "\n".join(lines) + "\n"
