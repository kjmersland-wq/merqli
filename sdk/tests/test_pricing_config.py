"""Guards on config/pricing.json, the single source of truth for prices."""

import json
from pathlib import Path

CONFIG = Path(__file__).resolve().parents[2] / "config" / "pricing.json"


def load() -> dict[str, object]:
    data = json.loads(CONFIG.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def test_plans_are_exactly_free_pro_monitor() -> None:
    plans = load()["plans"]
    assert isinstance(plans, dict)
    assert set(plans) == {"free", "pro", "monitor"}  # no lifetime plan in v1


def test_amounts_are_integer_minor_units() -> None:
    plans = load()["plans"]
    assert isinstance(plans, dict)
    for name, plan in plans.items():
        amount = plan["amount_minor"]
        assert isinstance(amount, int) and not isinstance(amount, bool), name
        assert amount >= 0, name


def test_plan_kinds() -> None:
    plans = load()["plans"]
    assert isinstance(plans, dict)
    assert plans["free"]["kind"] == "free"
    assert plans["pro"]["kind"] == "one_time_per_project"
    assert plans["monitor"]["kind"] == "subscription"
    assert plans["monitor"]["interval"] == "month"
