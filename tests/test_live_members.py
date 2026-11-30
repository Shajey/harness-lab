"""Tests for live members (C3), all offline.

The provider adapters are tested with stand-in clients: small objects shaped like the
SDK's replies. So these tests check the translation in both directions without any
network access, keys or cost.
"""

from types import SimpleNamespace

import pytest

from harness.budget import BudgetLedger
from harness.config import BudgetSettings, load_config
from harness.council.cli import confirm_live_run
from harness.council.round import Member, convene, worst_case_round_cost
from harness.kernel import Conversation, run_turn
from harness.providers import LiveCallNotAllowed, make_provider
from harness.providers.anthropic_api import FALLBACK_BETA, AnthropicProvider
from harness.providers.base import Message, ModelRequest, Text, ToolCall, ToolResult, ToolSpec
from harness.providers.fake import FakeProvider, say
from harness.providers.openai_api import OpenAIProvider

CONFIG = load_config()
SONNET = CONFIG.models["claude-sonnet-5-5"]
GPT = CONFIG.models["gpt-6-1-sol"]
FAKE = CONFIG.models["fake"]


class StubCreate:
    """Records the keyword arguments of one SDK call and returns a canned reply."""

    def __init__(self, reply):
        self.reply = reply
        self.calls = []

    def __call__(self, **kwargs):
        self.calls.append(kwargs)
        return self.reply


# --- The factory: paid providers only with live=True ---------------------------------


def test_paid_provider_is_refused_without_live():
    with pytest.raises(LiveCallNotAllowed):
        make_provider(SONNET)
    with pytest.raises(LiveCallNotAllowed):
        make_provider(GPT)


def test_fake_provider_needs_no_live_flag():
    assert isinstance(make_provider(FAKE), FakeProvider)


# --- Anthropic adapter -----------------------------------------------------------------


def _anthropic_reply(blocks, stop_reason="end_turn"):
    return SimpleNamespace(
        content=blocks, stop_reason=stop_reason, model="claude-sonnet-5-5-20261101",
        usage=SimpleNamespace(input_tokens=120, output_tokens=80,
                              cache_read_input_tokens=None, cache_creation_input_tokens=5),
    )


def test_anthropic_request_and_reply_are_translated():
    reply = _anthropic_reply([
        SimpleNamespace(type="thinking", thinking="private reasoning"),
        SimpleNamespace(type="text", text="Use JSON."),
        SimpleNamespace(type="tool_use", id="t1", name="lookup", input={"q": "x"}),
    ], stop_reason="tool_use")
    create = StubCreate(reply)
    client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=create)))
    provider = AnthropicProvider(SONNET, client=client)

    request = ModelRequest(
        system="Be brief.",
        messages=[
            Message("user", [Text("Hi")]),
            Message("assistant", [ToolCall("t0", "lookup", {"q": "y"})]),
            Message("user", [ToolResult("t0", "found", is_error=False)]),
        ],
        tools=[ToolSpec("lookup", "Look something up", {"type": "object"})],
        max_tokens=1234,
    )
    response = provider.complete(request)

    sent = create.calls[0]
    assert sent["model"] == SONNET.model_id and sent["max_tokens"] == 1234
    assert sent["system"] == "Be brief."
    assert sent["betas"] == [FALLBACK_BETA] and sent["fallbacks"] == "default"
    assert "temperature" not in sent  # rejected by current Claude models
    assert sent["messages"][1]["content"][0]["type"] == "tool_use"
    assert sent["messages"][2]["content"][0]["tool_use_id"] == "t0"
    assert sent["tools"][0]["name"] == "lookup"

    # Thinking is dropped; text and tool calls come back in the harness's own format.
    assert response.content == [Text("Use JSON."), ToolCall("t1", "lookup", {"q": "x"})]
    assert response.stop_reason == "tool_use"
    assert response.usage.input_tokens == 120 and response.usage.cache_read_tokens == 0
    assert response.usage.cache_write_tokens == 5
    assert response.model_id == "claude-sonnet-5-5-20261101"


# --- OpenAI adapter --------------------------------------------------------------------


def _openai_reply(text, status="completed", output=None, incomplete=None):
    return SimpleNamespace(
        output_text=text, status=status, output=output or [], incomplete_details=incomplete,
        model="gpt-6.1-sol-2026-10-01",
        usage=SimpleNamespace(input_tokens=1000, output_tokens=300,
                              input_tokens_details=SimpleNamespace(cached_tokens=400)),
    )


def _openai_provider(reply):
    create = StubCreate(reply)
    client = SimpleNamespace(responses=SimpleNamespace(create=create))
    return OpenAIProvider(GPT, client=client), create


def test_openai_request_and_reply_are_translated():
    provider, create = _openai_provider(_openai_reply("Use SQLite."))
    response = provider.complete(ModelRequest(
        system="Be brief.", messages=[Message("user", [Text("Hi")])], max_tokens=900))

    sent = create.calls[0]
    assert sent["model"] == "gpt-6.1-sol" and sent["instructions"] == "Be brief."
    assert sent["input"] == [{"role": "user", "content": "Hi"}]
    assert sent["max_output_tokens"] == 900
    assert sent["store"] is False  # the conversation is not kept on OpenAI's side

    assert response.text() == "Use SQLite." and response.stop_reason == "end_turn"
    # Cached tokens are moved out of input_tokens, so they are not paid for twice.
    assert response.usage.input_tokens == 600 and response.usage.cache_read_tokens == 400


def test_openai_refusal_and_cut_off_are_reported():
    refusal = [SimpleNamespace(content=[SimpleNamespace(type="refusal", refusal="No.")])]
    provider, _ = _openai_provider(_openai_reply("", output=refusal))
    assert provider.complete(ModelRequest("", [Message("user", [Text("x")])])
                             ).stop_reason == "refusal"

    cut = SimpleNamespace(reason="max_output_tokens")
    provider, _ = _openai_provider(_openai_reply("Half an", status="incomplete",
                                                 incomplete=cut))
    assert provider.complete(ModelRequest("", [Message("user", [Text("x")])])
                             ).stop_reason == "max_tokens"


def test_openai_refuses_tools_rather_than_dropping_them():
    provider, create = _openai_provider(_openai_reply("x"))
    request = ModelRequest("", [Message("user", [Text("x")])],
                           tools=[ToolSpec("t", "d", {"type": "object"})])
    with pytest.raises(NotImplementedError):
        provider.complete(request)
    assert create.calls == []  # nothing was sent


# --- Kernel, council and CLI ----------------------------------------------------------


def test_max_tokens_reaches_the_request(trace):
    provider = FakeProvider([say("ok")])
    run_turn(Conversation(), "hi", provider, [], trace, "sys", max_tokens=777)
    assert provider.requests[0].max_tokens == 777


def test_a_declined_member_is_named_not_left_blank(trace):
    declined = FakeProvider([say(""), say("CRITIQUE")])
    other = FakeProvider([say("ANSWER"), say("CRITIQUE")])
    chair = FakeProvider([say("SYNTHESIS")])
    result = convene("c1", "Q?", "", [Member("Alpha", FAKE, declined),
                                      Member("Beta", FAKE, other)],
                     Member("Chair", FAKE, chair), trace)
    assert result.answers["Alpha"] == "(Alpha declined to answer this answer.)"
    # The chair is told, rather than handed an empty answer.
    assert "Alpha declined" in chair.requests[0].messages[0].content[0].text


def test_worst_case_is_an_upper_bound_for_the_config():
    members = [Member("Claude", SONNET, None), Member("ChatGPT", GPT, None)]
    chair = Member("Chair", SONNET, None)
    worst = worst_case_round_cost("A short brief.", members, chair, max_tokens=16000)
    # Five calls of up to 16,000 output tokens at $10 per million is $0.80 of output
    # alone, plus input. The ceiling must cover at least that and stay under $2.
    assert 0.80 < worst < 2.00


def test_live_run_defaults_to_no(tmp_path, capsys):
    members = [Member("Claude", SONNET, None), Member("ChatGPT", GPT, None)]
    ledger = BudgetLedger(BudgetSettings(50, 45), tmp_path / "ledger.json")
    assert confirm_live_run("brief", members, members[0], 16000, ledger,
                            answer=lambda _: "") is False
    assert confirm_live_run("brief", members, members[0], 16000, ledger,
                            answer=lambda _: "y") is True
    out = capsys.readouterr().out
    assert "Worst case for this round: $" in out and "Hard cap: $50.00" in out
