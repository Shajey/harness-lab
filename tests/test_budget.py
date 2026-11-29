"""Tests for the budget ledger. Prices come from config, never from this file."""

import pytest

from harness.budget import (
    BudgetExceeded,
    BudgetLedger,
    SoftStopReached,
    actual_cost,
    estimate_input_tokens,
    worst_case_cost,
)
from harness.config import BudgetSettings, load_config
from harness.providers.base import Message, ModelRequest, Text, Usage

HAIKU = load_config().model_for("primary")
SETTINGS = BudgetSettings(hard_cap_usd=1.00, soft_stop_usd=0.90)


def _request(chars=3000, max_tokens=1000):
    return ModelRequest(system="", messages=[Message("user", [Text("x" * chars)])],
                        max_tokens=max_tokens)


def test_estimate_errs_high():
    # 3000 characters is about 750 real tokens; the estimate must be at least that.
    assert estimate_input_tokens(_request(3000)) >= 1000


def test_actual_cost_uses_config_prices():
    usage = Usage(input_tokens=1_000_000, output_tokens=1_000_000)
    assert actual_cost(HAIKU, usage) == pytest.approx(HAIKU.input_per_mtok + HAIKU.output_per_mtok)


def test_worst_case_covers_full_output():
    request = _request(max_tokens=2000)
    assert worst_case_cost(HAIKU, request) >= 2000 * HAIKU.output_per_mtok / 1_000_000


def test_spend_persists_across_ledger_objects(tmp_path):
    path = tmp_path / "ledger.json"
    BudgetLedger(SETTINGS, path).record(HAIKU, Usage(input_tokens=1_000_000, output_tokens=0))
    assert BudgetLedger(SETTINGS, path).spent() == pytest.approx(HAIKU.input_per_mtok)


def _ledger_with_spend(tmp_path, usd):
    path = tmp_path / "ledger.json"
    path.write_text(f'{{"spent_usd": {usd}}}')
    return BudgetLedger(SETTINGS, path)


def test_hard_cap_refuses_before_the_call(tmp_path):
    ledger = _ledger_with_spend(tmp_path, 0.9999)
    with pytest.raises(BudgetExceeded):
        ledger.check(HAIKU, _request())


def test_soft_stop_refuses_until_approved(tmp_path):
    ledger = _ledger_with_spend(tmp_path, 0.8999)
    with pytest.raises(SoftStopReached):
        ledger.check(HAIKU, _request())
    ledger.soft_stop_approved = True
    assert ledger.check(HAIKU, _request()) > 0


def test_hard_cap_holds_even_after_soft_stop_approval(tmp_path):
    ledger = _ledger_with_spend(tmp_path, 0.9999)
    ledger.soft_stop_approved = True
    with pytest.raises(BudgetExceeded):
        ledger.check(HAIKU, _request())
