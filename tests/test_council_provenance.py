"""Provenance: the harness, not the chair, decides who said what. All offline."""

import json
import random

from harness.config import load_config
from harness.council.render import render_brief
from harness.council.round import Member, convene
from harness.council.synthesis import parse_synthesis
from harness.providers.fake import FakeProvider, say
from harness.trace import read_trace

FAKE = load_config().models["fake"]
QUESTION = "Should the harness store memory in SQLite or JSON?"
ALPHA = "Use JSON files because one user does not need a database server."
BETA = "Use SQLite because queries over decisions will matter within a month."


def _chair_reply(quote_for_a: str, quote_for_b: str, extra_letter: str | None = None):
    sources = ["A", "B"] + ([extra_letter] if extra_letter else [])
    return json.dumps({
        "summary": "Member A prefers files; Member B prefers a database.",
        "agreements": [{"point": "Keep it simple", "sources": sources,
                        "quotes": {"A": quote_for_a, "B": quote_for_b}}],
        "disagreements": [], "options": [{"title": "JSON", "description": "", "pros": [],
                                          "cons": [], "sources": ["A"]}],
        "recommendation": {"option": 1, "reasoning": "Simpler.", "would_change_if": ""},
        "chair_additions": ["Measure before switching."],
    })


def _council(trace, chair_text, seed=0):
    alpha = Member("Alpha", FAKE, FakeProvider([say(ALPHA), say("critique by alpha")]))
    beta = Member("Beta", FAKE, FakeProvider([say(BETA), say("critique by beta")]))
    chair = Member("Chair", FAKE, FakeProvider([say(chair_text)]))
    return convene("c1", QUESTION, "", [alpha, beta], chair, trace, rng=random.Random(seed))


def _letter_of(result, name):
    return {v: k for k, v in result.letters.items()}[name]


def test_true_quotes_are_verified_and_names_restored():
    letters = {"A": "Alpha", "B": "Beta"}
    texts = {"Alpha": ALPHA, "Beta": BETA}
    s = parse_synthesis(_chair_reply("one user does not need a database server",
                                     "queries over decisions will matter"), letters, texts)
    assert s.provenance() == (2, 2)
    assert s.agreements[0].sources == ["Alpha", "Beta"]
    assert s.summary == "Alpha prefers files; Beta prefers a database."


def test_invented_and_misattributed_quotes_are_flagged():
    letters = {"A": "Alpha", "B": "Beta"}
    texts = {"Alpha": ALPHA, "Beta": BETA}
    # A's quote is invented; B's quote is real but is Alpha's words, not Beta's.
    s = parse_synthesis(_chair_reply("SQLite is always the answer",
                                     "one user does not need a database server"),
                        letters, texts)
    assert s.provenance() == (0, 2)


def test_a_letter_that_is_no_member_is_reported():
    s = parse_synthesis(_chair_reply("x", "y", extra_letter="C"),
                        {"A": "Alpha", "B": "Beta"}, {"Alpha": ALPHA, "Beta": BETA})
    assert s.unknown_labels == ["C"]


def test_letters_are_shuffled_between_councils(trace):
    seen = set()
    for seed in range(8):
        result = _council(trace, "not json", seed=seed)
        seen.add(result.letters["A"])
    assert seen == {"Alpha", "Beta"}  # "Member A" is not always the same model


def test_brief_marks_unverified_quotes_and_counts_provenance(trace):
    # Build the chair's reply after the letters are known, so it can cite them correctly.
    probe = _council(trace, "not json", seed=1)
    a, b = _letter_of(probe, "Alpha"), _letter_of(probe, "Beta")
    reply = json.loads(_chair_reply("x", "y"))
    reply["agreements"][0]["quotes"] = {a: "one user does not need a database server",
                                        b: "an invented sentence Beta never wrote"}
    result = _council(trace, json.dumps(reply), seed=1)
    brief = render_brief(result)
    assert "Provenance: 1 of 2 quotes found" in brief
    assert '"an invented sentence Beta never wrote" **[NOT FOUND]**' in brief
    assert "Measure before switching. [Chair]" in brief  # the chair's own points stay apart
    events = [e for e in read_trace(trace.path) if e["type"] == "provenance_checked"]
    assert events[-1]["data"]["quotes_found"] == 1


def test_unreadable_chair_reply_is_shown_as_written(trace):
    result = _council(trace, "Here are my thoughts, in prose.")
    brief = render_brief(result)
    assert "could not be read as a structured brief" in brief
    assert "Here are my thoughts, in prose." in brief
