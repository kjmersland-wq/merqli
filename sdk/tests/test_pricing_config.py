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


def test_free_pro_and_monitor_are_on_sale_with_the_set_prices() -> None:
    plans = load()["plans"]
    assert isinstance(plans, dict)
    status = {name: plan["status"] for name, plan in plans.items()}
    assert status == {"free": "available", "pro": "available", "monitor": "available"}
    assert plans["pro"]["amount_minor"] == 3900 and plans["pro"]["kind"] == "one_time_per_project"
    assert plans["monitor"]["amount_minor"] == 1200 and plans["monitor"]["interval"] == "month"


def test_pro_has_a_polar_link_or_todo_and_monitor_is_not_for_sale() -> None:
    """Merqli sells through Polar. Pro: empty link (TODO) or a polar.sh link. Monitor: not built."""
    plans = load()["plans"]
    assert isinstance(plans, dict)
    pro, monitor = plans["pro"], plans["monitor"]
    assert pro["purchasable"] is True and "dodo_product_id" not in pro
    url = pro["checkout_url"]
    assert url == "" or re.fullmatch(r"https://([a-z0-9-]+\.)?polar\.sh/\S+", url), url
    if url == "":
        assert "TODO" in pro["_todo_checkout_url"]
    assert monitor["purchasable"] is False and "checkout_url" not in monitor
    page = (ROOT / "web/src/pages/Pricing.tsx").read_text()
    assert "dodopayments" not in page and "paddle" not in page.lower()
    assert not re.search(r"\d{2,}\s?(EUR|USD)|[$€]\s?\d", page)  # no hard-coded price
