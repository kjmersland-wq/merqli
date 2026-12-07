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


def test_only_available_plans_are_for_sale() -> None:
    """Only Free is for sale. Pro and Monitor are not built, so they are coming soon."""
    plans = load()["plans"]
    assert isinstance(plans, dict)
    status = {name: plan["status"] for name, plan in plans.items()}
    assert status == {"free": "available", "pro": "coming_soon", "monitor": "coming_soon"}
    page = (Path(__file__).resolve().parents[2] / "web/src/pages/Pricing.tsx").read_text()
    assert "available" in page  # only available plans are listed
    assert "amount_minor" not in page  # no price is rendered on the page
    assert "href" not in page and "mailto" not in page  # no checkout link, no waitlist
