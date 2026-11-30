"""Tests for the live adapters, with stand-in clients. Nothing here reaches a real API.

They check translation only: our request becomes the provider's request, and the
provider's response (text, stop reason, token usage) becomes ours.
"""

from types import SimpleNamespace as NS

import pytest

from harness.config import load_config
from harness.providers import make_provider
from harness.providers.anthropic_api import FALLBACK_BETA
from harness.providers.base import Message, ModelRequest, Text, ToolSpec

CONFIG = load_config()
REQUEST = ModelRequest(
    system="be brief",
    messages=[Message("user", [Text("hello")]), Message("assistant", [Text("hi")]),
              Message("user", [Text("again")])],
    max_tokens=500,
)


class Recorder:
    """Records the keyword arguments of the call and returns a canned response."""

    def __init__(self, response):
        self.response = response
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return self.response


def anthropic_response(stop_reason="end_turn"):
    return NS(
        content=[NS(type="thinking", thinking=""), NS(type="text", text="Answer.")],
        stop_reason=stop_reason,
        usage=NS(input_tokens=12, output_tokens=7, cache_read_input_tokens=None,
                 cache_creation_input_tokens=3),
        model="claude-sonnet-5-5",
    )


def anthropic_client(response):
    recorder = Recorder(response)
    return NS(messages=recorder, beta=NS(messages=recorder)), recorder


def test_anthropic_request_and_response_translation():
    spec = CONFIG.models["claude-haiku-5-5"]  # no server fallback configured
    client, recorder = anthropic_client(anthropic_response())
    response = make_provider(spec, client=client).complete(REQUEST)

    (call,) = recorder.calls
    assert call["model"] == "claude-haiku-5-5"
    assert call["system"] == "be brief" and call["max_tokens"] == 500
    assert call["messages"][1] == {"role": "assistant", "content": [{"type": "text", "text": "hi"}]}
    assert "fallbacks" not in call
    assert response.text() == "Answer."  # thinking blocks are not part of the answer
    assert response.usage.input_tokens == 12 and response.usage.output_tokens == 7
    assert response.usage.cache_write_tokens == 3 and response.usage.cache_read_tokens == 0


def test_anthropic_uses_server_fallback_when_configured():
    spec = CONFIG.models["claude-sonnet-5-5"]
    client, recorder = anthropic_client(anthropic_response())
    make_provider(spec, client=client).complete(REQUEST)
    assert recorder.calls[0]["fallbacks"] == "default"
    assert recorder.calls[0]["betas"] == [FALLBACK_BETA]


@pytest.mark.parametrize("raw, ours", [("refusal", "refusal"), ("max_tokens", "max_tokens"),
                                       ("pause_turn", "end_turn")])
def test_anthropic_stop_reasons(raw, ours):
    client, _ = anthropic_client(anthropic_response(raw))
    spec = CONFIG.models["claude-haiku-5-5"]
    assert make_provider(spec, client=client).complete(REQUEST).stop_reason == ours


def openai_client(finish_reason="stop", cached=4):
    response = NS(
        choices=[NS(message=NS(content="Answer."), finish_reason=finish_reason)],
        usage=NS(prompt_tokens=20, completion_tokens=9,
                 prompt_tokens_details=NS(cached_tokens=cached)),
        model="gpt-5.4-mini",
    )
    recorder = Recorder(response)
    return NS(chat=NS(completions=recorder)), recorder


def test_openai_request_and_response_translation():
    client, recorder = openai_client()
    response = make_provider(CONFIG.models["gpt-5-4-mini"], client=client).complete(REQUEST)

    (call,) = recorder.calls
    assert call["model"] == "gpt-5.4-mini" and call["max_completion_tokens"] == 500
    assert call["messages"][0] == {"role": "system", "content": "be brief"}
    assert [m["role"] for m in call["messages"]] == ["system", "user", "assistant", "user"]
    assert response.text() == "Answer."
    # Cached tokens are split out so the ledger does not charge them twice.
    assert response.usage.input_tokens == 16 and response.usage.cache_read_tokens == 4


def test_openai_content_filter_is_a_refusal():
    client, _ = openai_client(finish_reason="content_filter")
    spec = CONFIG.models["gpt-5-4-mini"]
    assert make_provider(spec, client=client).complete(REQUEST).stop_reason == "refusal"


def test_live_adapters_refuse_tools_rather_than_drop_them():
    request = ModelRequest(system="", messages=REQUEST.messages,
                           tools=[ToolSpec("t", "d", {"type": "object"})])
    client, _ = openai_client()
    with pytest.raises(NotImplementedError):
        make_provider(CONFIG.models["gpt-5-4-mini"], client=client).complete(request)


def test_unverified_prices_are_marked():
    assert CONFIG.models["gpt-5-4-mini"].prices_verified is False
    assert CONFIG.models["claude-sonnet-5-5"].prices_verified is True
