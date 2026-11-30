"""Shared fixtures. Everything runs offline against the fake provider."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from harness.clock import FixedClock
from harness.trace import Trace

START = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)


@pytest.fixture
def clock():
    return FixedClock(START)


@pytest.fixture
def trace(clock, tmp_path: Path):
    return Trace(clock, runs_dir=tmp_path, run_id="test")


@pytest.fixture
def start():
    """The fixed time every test starts at."""
    return START
