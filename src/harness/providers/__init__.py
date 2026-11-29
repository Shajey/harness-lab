"""Provider adapters. The only place in the harness that knows about specific model APIs."""

from __future__ import annotations

from harness.config import ModelSpec

from .base import Provider


def make_provider(spec: ModelSpec, script=None) -> Provider:
    """Build the adapter for a model from the catalogue.

    Real providers arrive in increment 5. Until then, only the fake provider exists, so no
    code path in the repository can spend money.
    """
    if spec.provider == "fake":
        from .fake import FakeProvider

        return FakeProvider(script or [])
    raise NotImplementedError(
        f"Provider {spec.provider!r} is added in increment 5 (live smoke test)."
    )
