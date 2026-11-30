"""Load harness settings and the model catalogue from config/.

Why this exists: the model is the part of a harness most likely to change. Keeping its
name and prices in one data file means swapping or upgrading a model is a config edit,
and the rest of the harness (loop, budget ledger, trace) never names a model directly.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

CONFIG_DIR = Path(__file__).resolve().parents[2] / "config"


@dataclass(frozen=True)
class ModelSpec:
    """One model from config/models.toml: who serves it and what it costs."""

    name: str  # our name for it, e.g. "claude-haiku-5-5"
    provider: str  # which adapter talks to it: "anthropic" or "fake"
    model_id: str  # the exact ID sent to the provider's API
    input_per_mtok: float  # USD per million input tokens
    cached_input_per_mtok: float  # USD per million input tokens read from cache
    cache_write_per_mtok: float  # USD per million input tokens written to cache
    output_per_mtok: float  # USD per million output tokens (thinking included)
    prices_checked: str  # date the prices were last read from the provider's page
    max_prompt_tokens_at_this_price: int | None = None


@dataclass(frozen=True)
class BudgetSettings:
    hard_cap_usd: float
    soft_stop_usd: float


@dataclass(frozen=True)
class CouncilSeat:
    """One member of the Council: the name Shajey sees, and the model behind it."""

    name: str  # e.g. "Claude", "ChatGPT"
    model: str  # a name from models.toml


@dataclass(frozen=True)
class CouncilSettings:
    members: list[CouncilSeat]
    chair: str  # a name from models.toml
    # Upper limit on each reply, thinking included. It bounds the worst-case cost the
    # budget ledger checks before every call, so it is a cost setting as much as a
    # length one.
    max_tokens: int = 16000


@dataclass(frozen=True)
class HarnessConfig:
    models: dict[str, ModelSpec]  # every model in the catalogue, by name
    aliases: dict[str, str]  # role -> model name, e.g. "primary" -> "claude-haiku-5-5"
    budget: BudgetSettings
    council: CouncilSettings | None = None

    def model_for(self, role: str) -> ModelSpec:
        """Return the model assigned to a role such as "primary" or "offline"."""
        if role not in self.aliases:
            raise KeyError(f"No model alias named {role!r} in harness.toml")
        name = self.aliases[role]
        if name not in self.models:
            raise KeyError(f"Alias {role!r} points at {name!r}, which is not in models.toml")
        return self.models[name]


def load_config(config_dir: Path = CONFIG_DIR) -> HarnessConfig:
    """Read harness.toml and models.toml and check they agree."""
    with open(config_dir / "models.toml", "rb") as f:
        catalogue = tomllib.load(f)["models"]
    with open(config_dir / "harness.toml", "rb") as f:
        settings = tomllib.load(f)

    models = {name: ModelSpec(name=name, **fields) for name, fields in catalogue.items()}
    council = None
    if "council" in settings:
        council = CouncilSettings(
            members=[CouncilSeat(**seat) for seat in settings["council"]["members"]],
            chair=settings["council"]["chair"],
            max_tokens=settings["council"].get("max_tokens", 16000),
        )
    config = HarnessConfig(
        models=models,
        aliases=dict(settings["models"]),
        budget=BudgetSettings(**settings["budget"]),
        council=council,
    )

    # Fail early if an alias points at a model that does not exist.
    for role in config.aliases:
        config.model_for(role)
    if council is not None:
        for model_name in [seat.model for seat in council.members] + [council.chair]:
            if model_name not in models:
                raise KeyError(f"Council uses unknown model {model_name!r}")
    if config.budget.soft_stop_usd > config.budget.hard_cap_usd:
        raise ValueError("soft_stop_usd must not exceed hard_cap_usd")
    return config
