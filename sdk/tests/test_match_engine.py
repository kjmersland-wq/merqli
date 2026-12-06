"""Golden personas, scoring invariants, fee math, and message coverage."""

import json
import os
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from merqli.match import Answers, compute_fee, load_provider_data, recommend
from merqli.match.data import ENTITY_TYPES, PRODUCT_CATEGORIES
from merqli.match.engine import BASE_SCORE
from merqli.messages import LANGS, catalog, render
from merqli.money import Money

GOLDEN = Path(__file__).parent / "golden"
PERSONAS = json.loads((GOLDEN / "personas_input.json").read_text())
DATA = load_provider_data()


def run(answers: dict[str, object]):  # type: ignore[no-untyped-def]
    return recommend(Answers(**answers))  # type: ignore[arg-type]


def test_there_are_at_least_nineteen_personas() -> None:
    assert len(PERSONAS) >= 19


@pytest.mark.parametrize("persona", PERSONAS, ids=[p["id"] for p in PERSONAS])
def test_golden_persona(persona: dict[str, object]) -> None:
    rec = run(persona["answers"])  # type: ignore[arg-type]
    expect = persona["expect"]  # type: ignore[index]
    assert rec.best == expect["best"]
    assert [m.provider_id for m in rec.main] == expect["main"]
    assert [m.provider_id for m in rec.other_model] == expect["other_model"]
    assert {
        m.provider_id: m.main_reason.code for m in rec.not_available if m.main_reason
    } == expect["not_available"]
    assert [m.provider_id for m in rec.ranked if m.status == "eligible"] == expect["eligible"]
    advice = rec.tax_advice
    if expect["tax_advice"] is None:
        assert advice is None
    else:
        assert advice is not None
        assert advice.recommended == expect["tax_advice"]["recommended"]
        assert advice.confidence == expect["tax_advice"]["confidence"]
        assert [r.code for r in advice.reasons] == expect["tax_advice"]["reasons"]


def snapshot() -> list[dict[str, object]]:
    out = []
    for persona in PERSONAS:
        rec = run(persona["answers"])
        out.append({"id": persona["id"], "recommendation": rec.model_dump(mode="json")})
    return out


def test_snapshot_for_cross_language_conformance() -> None:
    """The web app's TypeScript matcher must reproduce this file exactly (web/src/match tests)."""
    path = GOLDEN / "personas_snapshot.json"
    current = snapshot()
    if os.environ.get("MERQLI_UPDATE_GOLDEN") == "1":
        path.write_text(json.dumps(current, indent=1, ensure_ascii=False, sort_keys=True) + "\n")
    stored = json.loads(path.read_text())
    assert stored == json.loads(json.dumps(current, sort_keys=True))


def test_pl_individual_stripe_is_excluded_by_the_override_with_its_source() -> None:
    rec = run({"country": "PL", "entity": "individual", "sells": ["saas"]})
    stripe = rec.get("stripe")
    assert stripe.status == "not_eligible" and stripe.main_reason is not None
    assert stripe.main_reason.source_url == "https://stripe.com/en-pl/legal/ssa/pl"


def test_example_fee_from_the_brief() -> None:
    rec = run({"country": "PL", "entity": "individual", "sells": ["saas"]})
    dodo = rec.get("dodo")
    assert dodo.fee is not None
    assert dodo.fee.provider_fee == Money(amount=156, currency="usd")
    assert dodo.fee.you_keep == Money(amount=2744, currency="usd")  # "$29 sale you keep $27.44"
    assert render("en", "match.score.fee", dodo.reasons[0].params).startswith("On your sale")


def test_tax_handling_decides_which_role_is_main() -> None:
    base = {"country": "NO", "entity": "sole_trader", "sells": ["saas"]}
    mor = run({**base, "tax_handling": "mor"})
    assert {m.provider_id for m in mor.other_model} >= {"stripe", "paypal", "mollie"}
    assert all(m.role == "processor" for m in mor.other_model)
    assert all(m.role == "merchant_of_record" for m in mor.main)
    own = run({**base, "tax_handling": "self"})
    assert all(m.role == "processor" for m in own.main)
    assert all(m.role == "merchant_of_record" for m in own.other_model)
    assert own.tax_advice is None and mor.tax_advice is None
    unsure = run(base)  # default
    assert unsure.tax_advice is not None and not unsure.other_model
    assert {m.role for m in unsure.main} == {"merchant_of_record", "processor"}


def test_legacy_wants_mor_maps_for_one_release() -> None:
    assert Answers(**{"wants_mor": True}).tax_handling == "mor"  # type: ignore[arg-type]
    assert Answers(**{"wants_mor": False}).tax_handling == "self"  # type: ignore[arg-type]
    both = Answers(**{"wants_mor": False, "tax_handling": "unsure"})  # type: ignore[arg-type]
    assert both.tax_handling == "unsure"  # the new field wins


def test_check_never_ranks_above_yes() -> None:
    for persona in PERSONAS:
        rec = run(persona["answers"])
        for section in (rec.main, rec.other_model):
            statuses = [m.status for m in section]
            assert statuses == sorted(statuses, key=lambda s: s != "eligible")


def test_every_point_has_a_reason_and_scores_add_up() -> None:
    for persona in PERSONAS:
        for match in run(persona["answers"]).ranked:
            if match.fit is None:
                assert match.status == "not_eligible"
                continue
            total = BASE_SCORE + sum(r.points or 0 for r in match.reasons)
            assert match.fit == max(0, min(100, total)), (persona["id"], match.provider_id)


def test_approximate_fees_are_flagged_and_do_not_win_the_fee_score() -> None:
    stripe = DATA.get("stripe")
    fee = compute_fee(DATA, stripe, Money(amount=2900, currency="usd"))
    assert fee.approximate and fee.approximate_reason == "fixed_local"
    managed = compute_fee(
        DATA, DATA.get("stripe_managed_payments"), Money(amount=2900, currency="usd")
    )
    assert managed.provider_fee.amount == round(2900 * 0.015 + 2900 * 0.035)  # builds on stripe
    eur = compute_fee(DATA, DATA.get("dodo"), Money(amount=4900, currency="eur"))
    assert eur.approximate and eur.approximate_reason == "fixed_other_currency"
    assert eur.provider_fee.amount == round(4900 * 0.04)


def test_fee_math_is_integer_and_conserves_money() -> None:
    for provider in DATA.providers:
        fee = compute_fee(DATA, provider, Money(amount=999, currency="usd"))
        assert isinstance(fee.provider_fee.amount, int)
        assert fee.you_keep + fee.provider_fee == fee.customer_pays


answers_strategy = st.builds(
    Answers,
    country=st.one_of(st.none(), st.sampled_from(["PL", "NO", "US", "GB", "DE", "SE", "FR", "JP"])),
    entity=st.one_of(st.none(), st.sampled_from(ENTITY_TYPES)),
    sells=st.lists(st.sampled_from(PRODUCT_CATEGORIES), unique=True, max_size=4).map(tuple),
    price_minor=st.integers(min_value=1, max_value=10_000_000),
    billing=st.sampled_from(["one_time", "subscription", "both"]),
    needs_license_keys=st.booleans(),
    tax_handling=st.sampled_from(["mor", "self", "unsure"]),
    monthly_sales=st.one_of(st.none(), st.sampled_from(["under_20", "20_to_200", "over_200"])),
    buyers=st.sampled_from(["mostly_home_country", "eu", "worldwide"]),
)


@settings(max_examples=200, deadline=None)
@given(answers_strategy)
def test_property_a_hard_no_never_ranks_as_eligible(answers: Answers) -> None:
    rec = recommend(answers)
    assert len(rec.ranked) == len(DATA.providers)
    for match in rec.ranked:
        entity = answers.entity
        provider = DATA.get(match.provider_id)
        hard_no = False
        if entity is not None:
            value = provider.entity[entity]
            override = provider.entity_overrides.get(answers.country or "")
            if override is not None and getattr(override, entity) is not None:
                value = getattr(override, entity)
            hard_no |= value == "no"
        hard_no |= any(provider.products.get(p, "check") == "no" for p in answers.sells)
        country_rule = provider.countries
        if answers.country is not None and (
            answers.country in country_rule.known_no
            or (
                country_rule.mode == "list"
                and country_rule.default == "no"
                and answers.country not in country_rule.known_yes
            )
        ):
            hard_no = True
        if hard_no:
            assert match.status == "not_eligible" and match.fit is None
            assert match in rec.not_available
        else:
            assert match.status != "not_eligible"
            assert match.fit is not None and 0 <= match.fit <= 100
    assert rec.best is None or rec.best in [m.provider_id for m in rec.main]
    assert recommend(answers) == rec  # deterministic


def test_every_message_key_exists_in_both_languages_and_renders() -> None:
    en = catalog("en")
    for lang in LANGS:
        assert set(en) == set(catalog(lang)), (lang, sorted(set(en) ^ set(catalog(lang))))
    for persona in PERSONAS:
        for match in run(persona["answers"]).ranked:
            for reason in match.reasons:
                for lang in LANGS:
                    text = render(lang, reason.message_key, reason.params)
                    assert text != reason.message_key and "{" not in text, reason.message_key


def test_quote_only_fee_is_never_cheapest_and_shows_no_keep_number() -> None:
    fee = compute_fee(DATA, DATA.get("fastspring"), Money(amount=2900, currency="usd"))
    assert fee.approximate and fee.approximate_reason == "quote_only"
    rec = run({"country": "PL", "entity": "company", "sells": ["saas"]})
    match = next(m for m in rec.ranked if m.provider_id == "fastspring")
    reason = next(r for r in match.reasons if r.code == "fee_score")
    assert reason.message_key == "match.score.fee_quote"
    assert reason.params == {}  # no "keep" or fee number is offered
    neutral = next(
        r.points
        for m in rec.ranked
        if m.provider_id == "stripe"
        for r in m.reasons
        if r.code == "fee_score"
    )
    assert reason.points == neutral  # same neutral half as any approximate fee
    # The baseline for "cheapest" ignores quote-only providers.
    cheapest_fee_points = max(
        r.points or 0
        for m in rec.ranked
        if m.provider_id != "fastspring"
        for r in m.reasons
        if r.code == "fee_score"
    )
    assert (reason.points or 0) <= cheapest_fee_points


def test_unsure_gives_the_recommended_role_a_named_bonus_with_a_reason() -> None:
    from merqli.match.tax import ROLE_FOR, TAX_ADVICE_BONUS

    rec = run({"country": "PL", "entity": "individual", "sells": ["saas"]})
    advice = rec.tax_advice
    assert advice is not None and advice.recommended == "mor"
    for match in rec.ranked:
        bonus = [r for r in match.reasons if r.code == "tax_advice"]
        if match.status != "not_eligible" and match.role == ROLE_FOR[advice.recommended]:
            assert [r.points for r in bonus] == [TAX_ADVICE_BONUS]
        else:
            assert not bonus


def test_data_forced_rule_wins_when_one_role_has_no_candidate() -> None:
    """With no Merchant of Record open to the answers, advice is forced to ``self`` (and back)."""
    from merqli.match.data import ProviderData

    answers = Answers(country="US", entity="company", sells=("services",))
    only_processors = ProviderData(
        verified_at_default=DATA.verified_at_default,
        providers=tuple(p for p in DATA.providers if p.role == "processor"),
        tax_context=DATA.tax_context,
    )
    forced = recommend(answers, only_processors).tax_advice
    assert forced is not None and forced.recommended == "self" and forced.confidence == "high"
    assert [r.code for r in forced.reasons] == ["tax_forced"]
    only_mors = ProviderData(
        verified_at_default=DATA.verified_at_default,
        providers=tuple(  # skip providers whose fees build on a processor we dropped
            p for p in DATA.providers if p.role == "merchant_of_record" and not p.fees.builds_on
        ),
        tax_context=DATA.tax_context,
    )
    forced_back = recommend(answers, only_mors).tax_advice
    assert forced_back is not None and forced_back.recommended == "mor"


def test_ties_go_to_mor_with_the_start_simple_reason() -> None:
    rec = run({"country": "US", "entity": "company", "sells": ["physical_goods"]})
    advice = rec.tax_advice
    assert advice is not None and advice.recommended == "mor" and advice.confidence == "low"
    assert advice.reasons[-1].code == "tax_tie"
    assert render("en", advice.reasons[-1].message_key, {}) == (
        "Start simple. You can switch later."
    )


def test_at_most_five_named_scored_rules() -> None:
    from merqli.match.tax import RULES

    assert len(RULES) <= 5 and len({r.id for r in RULES}) == len(RULES)


def test_worked_example_gap_flags_approximate_fees_and_never_invents_tax_work() -> None:
    rec = run(
        {
            "country": "PL",
            "entity": "individual",
            "sells": ["saas"],
            "monthly_sales": "under_20",
            "currency": "usd",
        }
    )
    example = rec.tax_advice.example if rec.tax_advice else None
    assert example is not None and example.sales_per_month == 10
    # Stripe's fixed fee is local-currency, so its estimate is approximate and no gap is given.
    assert example.approximate and example.yearly_gap is None
    rec2 = run(
        {"country": "PL", "entity": "company", "sells": ["saas"], "monthly_sales": "over_200"}
    )
    ex2 = rec2.tax_advice.example if rec2.tax_advice else None
    assert ex2 is not None
    if ex2.yearly_gap is not None:
        diff = ex2.mor_fee.provider_fee.amount - ex2.processor_fee.provider_fee.amount
        assert ex2.yearly_gap.amount == abs(diff) * 400 * 12
        assert not ex2.mor_fee.approximate and not ex2.processor_fee.approximate


def test_matcher_has_no_provider_specific_branch() -> None:
    from pathlib import Path

    root = Path(__file__).resolve().parents[1] / "merqli" / "match"
    ids = [p.id for p in DATA.providers]
    for name in ("engine.py", "tax.py", "fees.py"):
        text = (root / name).read_text("utf-8")
        for pid in ids:
            assert f'"{pid}"' not in text and f"'{pid}'" not in text, (name, pid)
