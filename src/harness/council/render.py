"""The decision brief as Markdown: the page Shajey decides from.

It always shows where each point came from, keeps disagreements visible, keeps the
chair's own points apart from the members', and marks any quote the harness could not
find word for word in that member's text. If the chair's reply could not be read as a
structured brief, its text is shown as written, clearly marked, rather than lost.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .synthesis import QuoteCheck, Synthesis

if TYPE_CHECKING:  # only for type hints; avoids a circular import with round.py
    from .round import CouncilResult


def render_brief(result: CouncilResult) -> str:
    cost = "offline (no cost)" if result.cost_usd is None else f"${result.cost_usd:.4f}"
    lines = [
        f"# Council {result.council_id}",
        "",
        f"**Question:** {result.question}",
        "",
        f"Members: {', '.join(result.answers)}. {result.chair}. Cost: {cost}.",
    ]
    s = result.structured
    if s is None or s.parse_error:
        reason = s.parse_error if s else "no synthesis"
        lines += ["", f"> The chair's reply could not be read as a structured brief ({reason}). "
                      "It is shown as written, without provenance checks.", "",
                  result.synthesis]
        return "\n".join(lines) + "\n"

    lines += ["", "## Summary", s.summary]
    lines += ["", "## Where they agree"]
    for point in s.agreements or []:
        lines.append(f"- {point.text} [{_who(point.sources)}]")
        lines += [f"  - {_evidence(c)}" for c in point.checks]
    if not s.agreements:
        lines.append("- None found.")

    lines += ["", "## Where they disagree"]
    for d in s.disagreements:
        lines.append(f"- **{d.point}**")
        for pos in d.positions:
            lines.append(f"  - {pos.member}: {pos.position}")
            if pos.check:
                lines.append(f"    - {_evidence(pos.check)}")
    if not s.disagreements:
        lines.append("- None found.")

    lines += ["", "## Options"]
    for i, option in enumerate(s.options, start=1):
        star = " (chair's recommendation)" if i == s.recommended_option else ""
        lines.append(f"{i}. **{option.title}** [{_who(option.sources)}]{star}")
        if option.description:
            lines.append(f"   {option.description}")
        lines += [f"   - Pro: {p}" for p in option.pros]
        lines += [f"   - Con: {c}" for c in option.cons]

    lines += ["", "## Recommendation [Chair]"]
    if s.recommended_option:
        title = s.options[s.recommended_option - 1].title
        lines.append(f"Option {s.recommended_option}, {title}. {s.reasoning}")
    else:
        lines.append(s.reasoning or "The chair made no recommendation.")
    if s.would_change_if:
        lines.append(f"\nWould change if: {s.would_change_if}")

    if s.chair_additions:
        lines += ["", "## The chair's own points (not from any member)"]
        lines += [f"- {a} [Chair]" for a in s.chair_additions]
    if s.open_questions:
        lines += ["", "## Open questions for Shajey"]
        lines += [f"- {q}" for q in s.open_questions]

    lines += ["", "---", provenance_line(s)]
    return "\n".join(lines) + "\n"


def provenance_line(s: Synthesis) -> str:
    found, given = s.provenance()
    line = f"Provenance: {found} of {given} quotes found word for word in the member's own text."
    if found < given:
        line += " Quotes marked [NOT FOUND] could not be verified."
    if s.unknown_labels:
        line += f" The chair cited members that do not exist: {', '.join(s.unknown_labels)}."
    return line


def _who(sources: list[str]) -> str:
    names = ["Chair" if s == "chair" else s for s in sources]
    return ", ".join(names) if names else "no source given"


def _evidence(check: QuoteCheck) -> str:
    flag = "" if check.verified else " **[NOT FOUND]**"
    return f'{check.member}: "{check.quote}"{flag}'
