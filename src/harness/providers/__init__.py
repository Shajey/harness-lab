"""Provider adapters. The only place in the harness that knows about specific model APIs."""

from __future__ import annotations

from typing import Any

from harness.config import ModelSpec

from .base import Provider


def make_provider(spec: ModelSpec, script=None, client: Any = None) -> Provider:
    """Build the adapter for a model from the catalogue.

    The live adapters create an SDK client (which reads the API key from the environment)
    only when no `client` is passed. Tests pass a stand-in client, so they never reach a
    real API. Whether a live call is allowed at all is decided by the app (--live) and
    the budget ledger, not here.
    """
    if spec.provider == "fake":
        from .fake import FakeProvider

        return FakeProvider(script or [])
    if spec.provider == "anthropic":
        from .anthropic_api import AnthropicProvider

        return AnthropicProvider(spec, client)
    if spec.provider == "openai":
        from .openai_api import OpenAIProvider

        return OpenAIProvider(spec, client)
    raise ValueError(f"No adapter for provider {spec.provider!r}")
