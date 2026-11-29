"""Tests for config loading. These prove models are swappable by editing config only."""

import shutil
from pathlib import Path

import pytest

from harness.config import CONFIG_DIR, load_config


def test_real_config_loads():
    config = load_config()
    assert config.model_for("primary").model_id == "claude-haiku-5-5"
    assert config.model_for("ceiling").model_id == "claude-sonnet-5-5"
    assert config.model_for("offline").provider == "fake"
    assert config.budget.hard_cap_usd == 50.0
    assert config.budget.soft_stop_usd == 45.0


def test_swapping_a_model_is_a_config_edit(tmp_path: Path):
    """Point the primary alias at another model and nothing else needs to change."""
    shutil.copytree(CONFIG_DIR, tmp_path, dirs_exist_ok=True)
    harness_toml = tmp_path / "harness.toml"
    text = harness_toml.read_text().replace(
        'primary = "claude-haiku-5-5"', 'primary = "claude-sonnet-5-5"'
    )
    harness_toml.write_text(text)

    config = load_config(tmp_path)
    assert config.model_for("primary").model_id == "claude-sonnet-5-5"


def test_alias_to_unknown_model_fails_early(tmp_path: Path):
    shutil.copytree(CONFIG_DIR, tmp_path, dirs_exist_ok=True)
    harness_toml = tmp_path / "harness.toml"
    harness_toml.write_text(
        harness_toml.read_text().replace('"claude-haiku-5-5"', '"no-such-model"', 1)
    )
    with pytest.raises(KeyError, match="no-such-model"):
        load_config(tmp_path)
