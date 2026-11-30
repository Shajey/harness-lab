"""Turn the chair's reply into a decision brief, and check its provenance.

Why this is code and not trust: the chair is a model, and a model can misattribute a
point or invent a quote. So the harness does two things the chair cannot fake:

    1. It maps the letters the chair used ("A", "B") back to member names, using the
       mapping only the harness holds.
    2. It checks every quote word for word against that member's own answer and
       critique. A quote that is not there is flagged as unverified in the brief.

If the chair's reply is not valid JSON, the brief still shows its text, clearly marked,
rather than failing the whole council after money has been spent.

Ported from the parallel Council build (PR #7), where this idea first appeared.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

CHAIR = "chair"


@dataclass(frozen=True)
class QuoteCheck:
    member: str  # member name, or the unknown label as given
    quote: str
    verified: bool  # True if the quote appears in that member's own text


@dataclass(frozen=True)
class Point:
    text: str
    sources: list[str]  # member names; "chair" for the chair's own points
    checks: list[QuoteCheck] = field(default_factory=list)


@dataclass(frozen=True)
class Position:
    member: str
    position: str
    check: QuoteCheck | None


@dataclass(frozen=True)
class Disagreement:
    point: str
    positions: list[Position]


@dataclass(frozen=True)
class Option:
    title: str
    description: str
    pros: list[str]
    cons: list[str]
    sources: list[str]


@dataclass
class Synthesis:
    summary: str = ""
    agreements: list[Point] = field(default_factory=list)
    disagreements: list[Disagreement] = field(default_factory=list)
    options: list[Option] = field(default_factory=list)
    recommended_option: int | None = None  # 1-based, as shown to Shajey
    reasoning: str = ""
    would_change_if: str = ""
    open_questions: list[str] = field(default_factory=list)
    chair_additions: list[str] = field(default_factory=list)
    unknown_labels: list[str] = field(default_factory=list)  # letters no member has
    parse_error: str | None = None  # set when the chair's reply was not usable JSON
    raw_text: str = ""

    def provenance(self) -> tuple[int, int]:
        """(quotes found word for word, quotes given)."""
        checks = self.quote_checks()
        return sum(c.verified for c in checks), len(checks)

    def quote_checks(self) -> list[QuoteCheck]:
        checks = [c for p in self.agreements for c in p.checks]
        checks += [p.check for d in self.disagreements for p in d.positions if p.check]
        return checks


def parse_synthesis(
    raw_text: str, label_to_member: dict[str, str], member_texts: dict[str, str]
) -> Synthesis:
    """`member_texts` maps member name to everything that member wrote this council."""
    result = Synthesis(raw_text=raw_text)
    try:
        data = _extract_json(raw_text)
    except ValueError as exc:
        result.parse_error = str(exc)
        return result

    def name(label: Any) -> str:
        label = str(label).strip().removeprefix("Member ").strip()
        if label.lower() == CHAIR:
            return CHAIR
        if label not in label_to_member:
            if label not in result.unknown_labels:
                result.unknown_labels.append(label)
            return f"unknown member {label!r}"
        return label_to_member[label]

    def check(label: Any, quote: Any) -> QuoteCheck:
        member = name(label)
        text = member_texts.get(member, "")
        return QuoteCheck(member, str(quote), _contains(text, str(quote)))

    def names_in(text: Any) -> str:
        """The chair writes "Member A" in prose too; show Shajey the real name."""
        return re.sub(
            r"\bMember ([A-Z])\b",
            lambda m: label_to_member.get(m.group(1), m.group(0)),
            str(text),
        )

    result.summary = names_in(data.get("summary", ""))
    for item in data.get("agreements", []):
        quotes = item.get("quotes", {}) or {}
        result.agreements.append(Point(
            text=names_in(item.get("point", "")),
            sources=[name(s) for s in item.get("sources", [])],
            checks=[check(label, quote) for label, quote in quotes.items()],
        ))
    for item in data.get("disagreements", []):
        positions = [
            Position(
                member=name(p.get("source", "?")),
                position=names_in(p.get("position", "")),
                check=check(p.get("source", "?"), p["quote"]) if p.get("quote") else None,
            )
            for p in item.get("positions", [])
        ]
        result.disagreements.append(Disagreement(names_in(item.get("point", "")), positions))
    for item in data.get("options", []):
        result.options.append(Option(
            title=names_in(item.get("title", "")),
            description=names_in(item.get("description", "")),
            pros=[names_in(p) for p in item.get("pros", [])],
            cons=[names_in(c) for c in item.get("cons", [])],
            sources=[name(s) for s in item.get("sources", [])],
        ))
    recommendation = data.get("recommendation", {}) or {}
    option = recommendation.get("option")
    if isinstance(option, int) and 1 <= option <= len(result.options):
        result.recommended_option = option
    result.reasoning = names_in(recommendation.get("reasoning", ""))
    result.would_change_if = names_in(recommendation.get("would_change_if", ""))
    result.open_questions = [names_in(q) for q in data.get("open_questions", [])]
    result.chair_additions = [names_in(a) for a in data.get("chair_additions", [])]
    return result


def _extract_json(text: str) -> dict:
    """Models sometimes wrap JSON in ``` fences or add a sentence around it."""
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        raise ValueError("no JSON object found in the chair's reply")
    try:
        data = json.loads(text[start : end + 1])
    except json.JSONDecodeError as exc:
        raise ValueError(f"the chair's reply is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("the chair's reply is JSON but not an object")
    return data


def _normalise(text: str) -> str:
    """Compare quotes ignoring case, spacing, markdown emphasis and curly quotes."""
    text = text.lower().replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    text = re.sub(r"[*_`]", "", text)
    return re.sub(r"\s+", " ", text).strip().strip("\"'.")


def _contains(haystack: str, quote: str) -> bool:
    needle = _normalise(quote)
    return bool(needle) and needle in _normalise(haystack)
