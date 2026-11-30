"""End-to-end tests of the terminal command, offline, with typed answers piped in."""

import importlib.util
from pathlib import Path

from harness.config import CONFIG_DIR

APP = CONFIG_DIR.parent / "apps" / "council.py"
_spec = importlib.util.spec_from_file_location("council_app", APP)
council_app = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(council_app)


def run(argv, answers, tmp_path: Path, monkeypatch, capsys) -> str:
    feed = iter(answers)
    monkeypatch.setattr("builtins.input", lambda prompt="": next(feed))
    code = council_app.main(argv, state_dir=tmp_path / "state", runs_dir=tmp_path / "runs")
    assert code == 0
    return capsys.readouterr().out


def test_offline_council_records_the_chosen_option(tmp_path, monkeypatch, capsys):
    out = run(["ask", "SQLite or JSON?", "--topic", "memory-store"],
              ["2", "keeps it simple"], tmp_path, monkeypatch, capsys)
    assert "DECISION BRIEF" in out and "Provenance: 2 of 2" in out
    assert "Recorded under topic 'memory-store'" in out

    listing = run(["decisions"], [], tmp_path, monkeypatch, capsys)
    assert "memory-store:" in listing and "reason: keeps it simple" in listing


def test_declining_records_nothing(tmp_path, monkeypatch, capsys):
    out = run(["ask", "SQLite or JSON?"], ["n"], tmp_path, monkeypatch, capsys)
    assert "No decision recorded." in out
    assert "No decisions yet." in run(["decisions"], [], tmp_path, monkeypatch, capsys)


def test_live_refuses_unverified_prices(tmp_path, monkeypatch, capsys):
    code = council_app.main(["ask", "q", "--live"], state_dir=tmp_path, runs_dir=tmp_path)
    out = capsys.readouterr().out
    assert code == 1
    assert "prices are not verified for gpt-5-4-mini" in out
    assert not (tmp_path / "budget.json").exists()  # stopped before anything was set up
