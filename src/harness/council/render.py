"""Plain-text views of a council, for the terminal.

The decision brief is the page Shajey decides from. It always shows where each point came
from, keeps disagreements visible, and marks any quote the harness could not verify.
"""

from __future__ import annotations

import textwrap

from .round import CouncilRun
from .synthesis import QuoteCheck, Synthesis

WIDTH = 88


def render_answers(run: CouncilRun) -> str:
    parts = []
    for name, answer in run.answers.items():
        parts.append(_heading(f"{name}: answer"))
        parts.append(_wrap(answer))
        if name in run.critiques:
            parts.append(_heading(f"{name}: critique of the others"))
            parts.append(_wrap(run.critiques[name]))
    return "\n".join(parts)


def render_brief(run: CouncilRun) -> str:
    s = run.synthesis
    lines = [_heading("DECISION BRIEF", "="), f"Question: {run.question}"]
    lines.append(f"Members: {', '.join(run.answers)}   Cost of this council: ${run.cost_usd:.4f}")
    if run.stopped:
        lines.append(f"\nSTOPPED EARLY: {run.stopped}")
    if s is None:
        return "\n".join(lines)
    if s.parse_error:
        lines.append(f"\nThe chair's reply could not be read as a structured brief "
                     f"({s.parse_error}). Its text is shown as written:\n")
        lines.append(_wrap(s.raw_text))
        return "\n".join(lines)

    lines += ["", _wrap(s.summary)]
    if s.agreements:
        lines.append("\nWhere members agree")
        for p in s.agreements:
            lines.append(_bullet(f"{p.text} [{_who(p.sources)}]"))
            lines += [_evidence(c) for c in p.checks]
    if s.disagreements:
        lines.append("\nWhere members disagree")
        for d in s.disagreements:
            lines.append(_bullet(d.point))
            for pos in d.positions:
                lines.append(_bullet(f"{pos.member}: {pos.position}", indent=4))
                if pos.check:
                    lines.append(_evidence(pos.check, indent=6))
    if s.options:
        lines.append("\nOptions")
        for i, o in enumerate(s.options, start=1):
            star = "  (recommended)" if i == s.recommended_option else ""
            lines.append(f"  {i}. {o.title} [{_who(o.sources)}]{star}")
            if o.description:
                lines.append(_wrap(o.description, indent=5))
            lines += [_bullet(f"+ {p}", indent=5, mark="") for p in o.pros]
            lines += [_bullet(f"- {c}", indent=5, mark="") for c in o.cons]
    if s.recommended_option:
        lines.append(f"\nChair's recommendation: option {s.recommended_option}")
        lines.append(_wrap(s.reasoning, indent=2))
        if s.would_change_if:
            lines.append(_wrap(f"Would change if: {s.would_change_if}", indent=2))
    if s.chair_additions:
        lines.append("\nThe chair's own points (not from any member)")
        lines += [_bullet(a) for a in s.chair_additions]
    lines.append("\n" + provenance_line(s))
    return "\n".join(lines)


def provenance_line(s: Synthesis) -> str:
    checks = s.quote_checks()
    verified = sum(c.verified for c in checks)
    line = (f"Provenance: {verified} of {len(checks)} quotes found word for word "
            "in the member's own text.")
    if verified < len(checks):
        line += " Unverified quotes are marked [NOT FOUND] above."
    if s.unknown_labels:
        line += f" The chair cited unknown members: {', '.join(s.unknown_labels)}."
    return line


def _who(sources: list[str]) -> str:
    return ", ".join(sources) if sources else "no source given"


def _evidence(check: QuoteCheck, indent: int = 4) -> str:
    flag = "" if check.verified else " [NOT FOUND]"
    return _wrap(f'{check.member}: "{check.quote}"{flag}', indent=indent)


def _heading(title: str, rule: str = "-") -> str:
    return f"\n{rule * 3} {title} {rule * max(3, WIDTH - len(title) - 5)}"


def _bullet(text: str, indent: int = 2, mark: str = "- ") -> str:
    return textwrap.fill(
        text, WIDTH, initial_indent=" " * indent + mark,
        subsequent_indent=" " * (indent + len(mark)),
    )


def _wrap(text: str, indent: int = 0) -> str:
    paragraphs = [p for p in text.strip().split("\n") if p.strip()]
    return "\n".join(
        textwrap.fill(p, WIDTH, initial_indent=" " * indent, subsequent_indent=" " * indent)
        for p in paragraphs
    )
