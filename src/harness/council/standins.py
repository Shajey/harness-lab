"""Stand-in members for offline councils: the whole flow, no model, no cost.

Why: Shajey should be able to run `council ask "..."` today and see every stage (the
brief, independent answers, anonymous critique, the attributed synthesis, deciding and
remembering) before any API key exists. The stand-ins answer from templates, with two
deliberately different stances so the disagreement section has something to show.
Everything they write is marked "(stand-in)" so it is never mistaken for real advice.
"""

from __future__ import annotations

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
                f"(stand-in {name}) Response A: strongest point is its clear "
                "recommendation; weakest is that it under-weights my main concern. "
                f"It does not change my view. My recommendation now: {stance}."
            )
        raise ValueError("stand-in members only answer and critique")

    return ResponderProvider(respond)


def standin_chair(member_names: list[str]) -> ResponderProvider:
    """A scripted chair that writes a brief in the required structure, with sources."""
    first, second = member_names[0], member_names[1]

    def respond(request: ModelRequest) -> ModelResponse:
        if request.system != prompts.CHAIR_SYSTEM:
            raise ValueError("the stand-in chair only synthesises")
        request_text = request.messages[-1].content[0].text
        question = request_text.split("\n")[1]  # the line after "# Question from Shajey"
        return say(
            f"## Question\n(stand-in chair) {question}\n\n"
            "## Where they agree\n"
            f"- The first users are Shajey alone [{first}, {second}]\n\n"
            "## Where they disagree\n"
            f"- Start small and extend later [{first}] vs design for the larger version "
            f"now [{second}]\n\n"
            "## Options\n"
            f"- **Start small.** Pros: low cost and complexity. Cons: may need rework. "
            f"[{first}]\n"
            f"- **Design for scale.** Pros: avoids a rewrite. Cons: slower to first use. "
            f"[{second}]\n\n"
            "## Recommendation [Chair]\n"
            "Start small, because the first users are known and few. [Chair]\n\n"
            "## Open questions for Shajey\n"
            "- How soon would the larger version really be needed? [Chair]\n"
        )

    return ResponderProvider(respond)
