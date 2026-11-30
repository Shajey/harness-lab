"""Council settings from config/council.toml: who sits on the council and who chairs it."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

from harness.config import CONFIG_DIR, HarnessConfig, ModelSpec


@dataclass(frozen=True)
class MemberSettings:
    name: str  # how Shajey sees the member: "Claude", "ChatGPT"
    model: ModelSpec


@dataclass(frozen=True)
class CouncilSettings:
    members: list[MemberSettings]
    chair: ModelSpec
    critique: bool
    answer_max_tokens: int
    synthesis_max_tokens: int
    recent_decisions: int

    def models_in_use(self) -> list[ModelSpec]:
        return [m.model for m in self.members] + [self.chair]


def load_council(config: HarnessConfig, config_dir: Path = CONFIG_DIR) -> CouncilSettings:
    with open(config_dir / "council.toml", "rb") as f:
        data = tomllib.load(f)["council"]

    def model(name: str) -> ModelSpec:
        if name not in config.models:
            raise KeyError(f"council.toml names model {name!r}, which is not in models.toml")
        return config.models[name]

    members = [MemberSettings(m["name"], model(m["model"])) for m in data["members"]]
    names = [m.name for m in members]
    if len(members) < 2:
        raise ValueError("A council needs at least two members.")
    if len(set(names)) != len(names):
        raise ValueError(f"Member names must be unique: {names}")
    return CouncilSettings(
        members=members,
        chair=model(data["chair"]),
        critique=data.get("critique", True),
        answer_max_tokens=data.get("answer_max_tokens", 8000),
        synthesis_max_tokens=data.get("synthesis_max_tokens", 8000),
        recent_decisions=data.get("recent_decisions", 20),
    )
