"""Provider adapters. The only place in the harness that knows about specific model APIs."""

from __future__ import annotations

from harness.config import ModelSpec

from .base import Provider


class LiveCallNotAllowed(RuntimeError):
    """Someone asked for a paid provider without saying `live=True`."""


def make_provider(spec: ModelSpec, script=None, live: bool = False) -> Provider:
    """Build the adapter for a model from the catalogue.

    Paid providers are built only when the caller passes `live=True`, which only the
    `--live` command-line path does. So a test, or any code that forgets, cannot reach a
    paid API by accident: it gets an error before any client is created.
    """
    if spec.provider == "fake":
        from .fake import FakeProvider

        return FakeProvider(script or [])
    if not live:
        raise LiveCallNotAllowed(
            f"{spec.name} is a paid model. Paid providers are built only for --live runs."
        )
    # Imported here so that offline runs never load a provider SDK.
    if spec.provider == "anthropic":
        from .anthropic_api import AnthropicProvider

        return AnthropicProvider(spec)
    if spec.provider == "openai":
        from .openai_api import OpenAIProvider

        return OpenAIProvider(spec)
    raise NotImplementedError(f"No adapter for provider {spec.provider!r}")
