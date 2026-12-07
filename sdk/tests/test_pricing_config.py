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


def test_pro_is_for_sale_and_monitor_is_coming_soon() -> None:
    """Pro is on sale. Monitor is not built, so it is coming soon (no pre-launch sales)."""
    plans = load()["plans"]
    assert isinstance(plans, dict)
    status = {name: plan["status"] for name, plan in plans.items()}
    assert status == {"free": "available", "pro": "available", "monitor": "coming_soon"}
    assert plans["pro"]["amount_minor"] == 3900
    assert plans["monitor"]["amount_minor"] == 700


def test_pro_checkout_link_is_one_config_value() -> None:
    """The Dodo checkout link lives only in config/pricing.json. Empty means not set yet."""
    plans = load()["plans"]
    assert isinstance(plans, dict)
    url = plans["pro"]["checkout_url"]
    assert isinstance(url, str)
    assert url == "" or re.fullmatch(r"https://[\w.-]*dodopayments\.com/\S+", url), url
    assert "checkout_url" not in plans["monitor"] and "checkout_url" not in plans["free"]
    page = (ROOT / "web/src/pages/Pricing.tsx").read_text()
    assert "pricing.plans.pro.checkout_url" in page
    assert "dodopayments" not in page  # the link is never hard-coded in the page
    assert not re.search(r"\d{2,}\s?(EUR|USD)|[$€]\s?\d", page)  # no hard-coded price


def test_monitor_has_no_buy_button_and_a_waitlist() -> None:
    page = (ROOT / "web/src/pages/Pricing.tsx").read_text()
    assert 'id === "pro" && forSale' in page  # only Pro can render a buy button
    assert "pricing.waitlist.monitor" in page
