"""Offline stand-ins for council members and the chair. They cost nothing.

Why this exists: Shajey should be able to run a whole council, read the decision brief,
record a decision and inspect the trace without an API key or any spend. These stand-ins
follow the same protocol as real models (same prompts in, same shapes out), so the
harness code exercised offline is exactly the code that runs live.

They are obviously canned: every reply starts with "(offline ...)".
"""

from __future__ import annotations

import json
import re

from harness.providers.base import ModelRequest, ModelResponse
from harness.providers.fake import ResponderProvider, say

from . import prompts

# Two canned points of view, so the offline brief has something to agree and disagree on.
_STANCES = [
    (
        "Start with the simplest option that can be reversed later.",
        "Simplicity keeps the design easy to inspect while real usage teaches us what matters.",
        "The risk is that we outgrow it quickly and pay for a migration.",
    ),
    (
        "Choose the more robust option now, because changing it later will be costly.",
        "Early structure prevents rework once real data and real users depend on it.",
        "The risk is spending effort on robustness we may never need.",
    ),
]


def offline_member(name: str, index: int) -> ResponderProvider:
    recommendation, reason, risk = _STANCES[index % len(_STANCES)]

    def respond(request: ModelRequest) -> ModelResponse:
        if request.system == prompts.CRITIC_SYSTEM:
            return say(
                f"(offline {name}, critique) I agree that the decision should stay easy to "
                f"revisit. I disagree with any answer that ignores cost of change. Every answer "
                f"missed how we will measure success. I keep my recommendation."
            )
        question = _question(request.messages[0].content[0].text)
        return say(
            f"(offline {name}) {recommendation} {reason} {risk} "
            f"This is a canned answer to: {question}"
        )

    return ResponderProvider(respond)


def offline_chair() -> ResponderProvider:
    """Builds a valid synthesis from whatever answers it is given, quoting each one's
    first sentence, so the harness's quote check has real text to verify."""

    def respond(request: ModelRequest) -> ModelResponse:
        text = request.messages[0].content[0].text
        answers_part = text.split("## Members' critiques")[0]
        blocks = re.findall(
            r'<member_response label="([A-Z])">\n(.*?)\n</member_response>', answers_part, re.S
        )
        firsts = {label: _first_sentence(body) for label, body in blocks}
        labels = sorted(firsts)
        options = [
            {"title": " ".join(firsts[label].split()[:6]).rstrip(",."),
             "description": firsts[label],
             "pros": ["Has a clear owner in the council"], "cons": ["Offline example only"],
             "sources": [label]}
            for label in labels
        ]
        synthesis = {
            "summary": "(offline chair) The members split between simple-first and robust-now.",
            "agreements": [],
            "disagreements": [{
                "point": "How much structure to build now",
                "positions": [
                    {"source": label, "position": firsts[label], "quote": firsts[label]}
                    for label in labels
                ],
            }],
            "options": options,
            "recommendation": {
                "option": 1, "reasoning": "(offline chair) Canned recommendation.",
                "would_change_if": "Real usage showed the simple option failing.",
            },
            "chair_additions": ["(offline chair) Decide how success will be measured."],
        }
        return say(json.dumps(synthesis, indent=2))

    return ResponderProvider(respond)


def _question(brief: str) -> str:
    match = re.search(r"## Question\n(.*?)(\n\n|$)", brief, re.S)
    return match.group(1).strip() if match else "the question"


def _first_sentence(body: str) -> str:
    """The first sentence after the "(offline ...)" tag."""
    body = re.sub(r"^\(offline[^)]*\)\s*", "", body.strip())
    return body.split(". ")[0].rstrip(".") + "."
