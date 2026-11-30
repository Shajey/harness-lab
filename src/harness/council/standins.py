"""Stand-in members for offline councils: the whole flow, no model, no cost.

Why: Shajey should be able to run `council ask "..."` today and see every stage (the
brief, independent answers, anonymous critique, the attributed synthesis, deciding and
remembering) before any API key exists. The stand-ins answer from templates, with two
deliberately different stances so the disagreement section has something to show.
Everything they write is marked "(stand-in)" so it is never mistaken for real advice.
"""

from __future__ import annotations

import json
import re

from harness.providers.base import ModelRequest, ModelResponse
from harness.providers.fake import ResponderProvider, say

from . import prompts

STANCES = [
    ("start small and simple, then extend once real use shows what is needed",
     "keeps cost and complexity low", "may need rework later"),
    ("design for the larger version now, so the first build does not have to be redone",
     "avoids a later rewrite", "slower to a first working version"),
]


def standin_member(index: int, name: str) -> ResponderProvider:
    """A scripted member with a fixed stance, chosen by its seat number."""
    stance, pro, con = STANCES[index % len(STANCES)]

    def respond(request: ModelRequest) -> ModelResponse:
        if request.system == prompts.MEMBER_SYSTEM:
            return say(
                f"(stand-in {name}) Recommendation: {stance}.\n\n"
                f"Reasoning: this {pro}. The trade-off is that it {con}. "
                "Assumption: the first users are Shajey alone."
            )
        if request.system == prompts.CRITIC_SYSTEM:
            return say(
                f"(stand-in {name}) The other answer: strongest point is its clear "
                "recommendation; weakest is that it under-weights my main concern. "
                f"It does not change my view. My recommendation now: {stance}."
            )
        raise ValueError("stand-in members only answer and critique")

    return ResponderProvider(respond)


def standin_chair(member_names: list[str]) -> ResponderProvider:
    """A scripted chair that replies with a structured brief, citing letters and quotes.

    Like a real chair, it sees only letters. It quotes each member's recommendation from
    the text in front of it, so the harness's quote check finds every quote.
    """

    def respond(request: ModelRequest) -> ModelResponse:
        if request.system != prompts.CHAIR_SYSTEM:
            raise ValueError("the stand-in chair only synthesises")
        text = request.messages[-1].content[0].text
        answers = dict(re.findall(
            r'<member_response label="([A-Z])">\n.*?Recommendation: ([^.]+)\.', text, re.S))
        letters = sorted(answers)[:2]
        # Letters are shuffled per council, so find which letter holds which stance.
        small = next((k for k in letters if answers[k].startswith("start small")), letters[0])
        ahead = next(k for k in letters if k != small)
        brief = {
            "summary": "(stand-in chair) The members agree on who the first users are and "
                       "disagree on how far to design ahead.",
            "agreements": [{
                "point": "The first users are Shajey alone.", "sources": letters,
                "quotes": {k: "Assumption: the first users are Shajey alone" for k in letters},
            }],
            "disagreements": [{
                "point": "How far to design ahead",
                "positions": [{"source": k, "position": answers[k], "quote": answers[k]}
                              for k in letters],
            }],
            "options": [
                {"title": "Start small", "description": answers[small],
                 "pros": ["low cost and complexity"], "cons": ["may need rework"],
                 "sources": [small]},
                {"title": "Design ahead", "description": answers[ahead],
                 "pros": ["avoids a rewrite"], "cons": ["slower to first use"],
                 "sources": [ahead]},
            ],
            "recommendation": {"option": 1, "reasoning": "The first users are known and few.",
                               "would_change_if": "Other people start using it soon."},
            "open_questions": ["How soon would the larger version really be needed?"],
            "chair_additions": ["Revisit after ten real councils."],
        }
        return say(json.dumps(brief, indent=2))

    return ResponderProvider(respond)
