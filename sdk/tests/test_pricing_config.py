"""Guards on config/pricing.json, the single source of truth for prices."""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "config" / "pricing.json"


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


def test_free_pro_and_monitor_are_on_sale_with_dodo_prices() -> None:
    plans = load()["plans"]
    assert isinstance(plans, dict)
    status = {name: plan["status"] for name, plan in plans.items()}
    assert status == {"free": "available", "pro": "available", "monitor": "available"}
    assert plans["pro"]["amount_minor"] == 3900 and plans["pro"]["kind"] == "one_time_per_project"
    assert plans["monitor"]["amount_minor"] == 1200 and plans["monitor"]["interval"] == "month"


def test_pricing_page_has_no_checkout_or_product_ids() -> None:
    """The pricing page shows prices only: no checkout links, buy buttons or product ids."""
    plans = load()["plans"]
    assert isinstance(plans, dict)
    for name in ("pro", "monitor"):
        assert "checkout_url" not in plans[name] and "dodo_product_id" not in plans[name]
    page = (ROOT / "web/src/pages/Pricing.tsx").read_text()
    assert "checkout" not in page.replace("There is no checkout on this page", "")
    assert "dodopayments" not in page
    assert not re.search(r"\d{2,}\s?(EUR|USD)|[$€]\s?\d", page)  # no hard-coded price
