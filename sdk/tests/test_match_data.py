"""Provider data: schema, sources, freshness, and the YAML boolean traps."""

import warnings
from datetime import date, timedelta
from decimal import Decimal

import pytest

from merqli.match.data import (
    ENTITY_TYPES,
    PRODUCT_CATEGORIES,
    load_provider_data,
    parse_provider_data,
)

DATA = load_provider_data()
GROUPS = ("fees", "entity", "countries", "products", "features")


def test_expected_providers_and_exclusion() -> None:
    ids = {p.id for p in DATA.providers}
    assert ids == {
        "dodo", "paddle", "polar", "creem", "freemius", "stripe", "stripe_managed_payments",
        "fastspring", "gumroad", "paypal", "mollie",
    }  # fmt: skip
    assert "lemon_squeezy" not in ids
    assert [x.id for x in DATA.excluded] == ["lemon_squeezy"]


def test_every_group_has_a_resolvable_source() -> None:
    inherited: list[str] = []
    for provider in DATA.providers:
        groups = list(GROUPS) + (["site"] if provider.site_requirements else [])
        for group in groups:
            url, was_inherited = provider.source_for(group)
            assert url and url.startswith("https://"), f"{provider.id}.{group} has no source"
            if was_inherited:
                inherited.append(f"{provider.id}.{group}")
    if inherited:  # visible in CI output, not a failure: these groups need their own source
        warnings.warn(
            f"rule groups using an inherited source: {', '.join(inherited)}", stacklevel=1
        )


def test_site_requirements_sources_and_ids_unique() -> None:
    for provider in DATA.providers:
        ids = [r.id for r in provider.site_requirements]
        assert len(ids) == len(set(ids)), provider.id
        if provider.site_requirements:
            assert provider.site_source, provider.id
    for excluded in DATA.excluded:
        assert excluded.source.startswith("https://")


def test_every_rule_has_verified_at_and_staleness_is_only_a_warning() -> None:
    today = date.today()
    for provider in DATA.providers:
        assert isinstance(provider.verified_at, date)
        if today - provider.verified_at > timedelta(days=120):
            warnings.warn(f"{provider.id} rules last verified {provider.verified_at}", stacklevel=1)


def test_all_entities_and_products_are_covered_by_valid_values() -> None:
    for provider in DATA.providers:
        assert set(provider.entity) == set(ENTITY_TYPES), provider.id
        assert set(provider.products) <= set(PRODUCT_CATEGORIES), provider.id
        # Categories a provider does not list are treated as "check" by the matcher, never "no".
        assert all(v in ("yes", "no", "check") for v in provider.products.values()), provider.id


def test_norway_is_not_boolean_false() -> None:
    assert "NO" in DATA.get("dodo").countries.known_yes
    for provider in DATA.providers:
        for code in provider.countries.known_yes + provider.countries.known_no:
            assert len(code) == 2 and code.isupper()


def test_loader_rejects_unquoted_norway() -> None:
    bad = "verified_at_default: '2026-12-06'\nproviders:\n  x:\n    name: X\n"
    bad += "    role: processor\n    adapter_status: none\n    fees: {}\n    entity: {}\n"
    bad += "    countries: { mode: list, known_yes: [PL, NO], default: check }\n"
    with pytest.raises(ValueError, match="quoted"):
        parse_provider_data(bad)


def test_yes_no_booleans_become_strings() -> None:
    dodo = DATA.get("dodo")
    assert dodo.entity["individual"] == "yes"
    assert dodo.products["physical_goods"] == "no"
    assert dodo.products["services"] == "check"


def test_seed_values_are_exactly_as_supplied() -> None:
    dodo, paddle, stripe = DATA.get("dodo"), DATA.get("paddle"), DATA.get("stripe")
    assert (dodo.fees.percent, dodo.fees.fixed_usd) == (Decimal("4"), Decimal("0.4"))
    assert (paddle.fees.percent, paddle.fees.fixed_usd) == (Decimal("5"), Decimal("0.5"))
    assert stripe.entity_overrides["PL"].individual == "no"
    assert DATA.get("stripe_managed_payments").fees.builds_on == "stripe"
    mor = paddle.requirement("mor_clause")
    assert mor is not None and mor.copy_text and mor.copy_text.startswith("Our order process")
    assert DATA.get("freemius").site_requirements == ()


def _walk(node: object) -> list[object]:
    if isinstance(node, dict):
        return [v for x in node.values() for v in _walk(x)]
    if isinstance(node, list | tuple):
        return [v for x in node for v in _walk(x)]
    return [node]


def test_every_connect_block_lists_http_sources() -> None:
    data = load_provider_data()
    blocks = [p for p in data.providers if p.connect is not None]
    assert {p.id for p in blocks} == {
        "dodo", "paddle", "polar", "creem", "freemius", "stripe",
        "fastspring", "gumroad", "paypal", "mollie",
    }  # fmt: skip
    for p in blocks:
        assert p.connect is not None
        assert p.connect.sources, p.id
        assert all(s.startswith("https://") for s in p.connect.sources), p.id
        assert p.verified_at, p.id


def test_no_raw_boolean_reaches_the_matcher_or_connect_data() -> None:
    data = load_provider_data().model_dump(mode="json")
    for provider in data["providers"]:
        provider["fees"].pop("quote_only")  # the one real boolean in the schema
    assert [v for v in _walk(data) if isinstance(v, bool)] == []


def test_connect_capability_values_are_known_words_or_free_text() -> None:
    known = {"yes", "no", "check", "on_create", "separate_call", "embedded", "dashboard_only",
             "link_builder", "none_unsigned", "none_verify_via_api"}  # fmt: skip
    for p in load_provider_data().providers:
        if p.connect is None:
            continue
        for name, value in p.connect.capabilities.items():
            if name == "test_event_other":
                continue
            assert value in known, (p.id, name, value)


def test_connect_links_and_test_cards_follow_the_check_rule() -> None:
    d = load_provider_data()
    assert d.get("dodo").connect.test_cards == "check"  # type: ignore[union-attr]
    cards = d.get("paddle").connect.test_cards  # type: ignore[union-attr]
    assert cards != "check" and cards[0].number == "4242 4242 4242 4242"
    assert d.get("polar").connect.golive_verified == "no"  # type: ignore[union-attr]


def test_every_user_facing_provider_string_has_every_language() -> None:
    from merqli.match.data import load_provider_data

    for provider in load_provider_data().providers:
        if provider.review_time is not None:
            assert set(provider.review_time) == {"en", "no", "pl", "sv", "de"}, provider.id
            assert all(v.strip() for v in provider.review_time.values()), provider.id


def test_every_merchant_of_record_has_a_role_source() -> None:
    for p in DATA.providers:
        if p.role == "merchant_of_record":
            assert p.role_source, p.id
            assert p.role_source == "check" or p.role_source.startswith("https://"), p.id


def test_new_providers_follow_the_data_rules() -> None:
    for pid in ("fastspring", "gumroad", "paypal", "mollie"):
        p = DATA.get(pid)
        assert p.adapter_status == "none"
        assert p.site_requirements == ()
        assert p.verified_at.isoformat() == "2026-12-06"
        for group in GROUPS:
            url, _ = p.source_for(group)
            assert url and url.startswith("https://"), (pid, group)
    assert DATA.get("fastspring").fees.quote_only
    assert DATA.get("paypal").role_source == "check"
    # Unlisted product categories stay "check" (never silently "no").
    assert "services" not in DATA.get("paypal").products


def test_payout_summaries_have_every_language_and_a_source() -> None:
    filled = [p for p in DATA.providers if p.payout is not None]
    assert {p.id for p in filled} == {"gumroad", "mollie"}
    for p in filled:
        assert p.payout is not None
        assert set(p.payout.summary) == {"en", "no", "pl", "sv", "de"}
        assert p.payout.source.startswith("https://")


def test_country_lists_are_two_letter_codes_and_norway_is_a_string() -> None:
    for pid in ("fastspring", "gumroad", "mollie"):
        c = DATA.get(pid).countries
        for code in (*c.known_yes, *c.known_no):
            assert isinstance(code, str) and len(code) == 2 and code.isupper()
    assert "NO" in DATA.get("mollie").countries.known_yes
    assert "NO" in DATA.get("gumroad").countries.known_yes
