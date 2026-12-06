from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("lint_copy", ROOT / "scripts" / "lint_copy.py")
assert spec and spec.loader
lint = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lint)

RULES: dict[str, Any] = lint.load_rules()


def check(en: dict[str, str], no: dict[str, str]) -> list[str]:
    return lint.lint_pair(en, no, RULES, ("en.json", "no.json"), "no")


GOOD_EN = {
    "a.body": "Paste your test key. Merqli sets up the product and the webhook.",
    "a.title": "Find your provider",
}
GOOD_NO = {
    "a.body": "Lim inn testnøkkelen. Merqli lager produktet og webhooken.",
    "a.title": "Finn betalingsleverandøren din",
}


def test_passing_fixture_is_clean() -> None:
    assert check(GOOD_EN, GOOD_NO) == []


@pytest.mark.parametrize(
    ("en_text", "needle"),
    [
        ("Seamlessly connect your provider.", "seamlessly"),
        ("We leverage a robust engine.", "leverage"),
        ("In today's digital landscape, we help.", "digital landscape"),
        ("Please paste the key.", "please"),
        ("Let's dive in.", "dive in"),
        ("Furthermore, it works.", "Furthermore,"),
    ],
)
def test_banned_english_phrases(en_text: str, needle: str) -> None:
    problems = check({**GOOD_EN, "a.body": en_text}, GOOD_NO)
    assert any("banned phrase" in p and needle.lower() in p.lower() for p in problems), problems


@pytest.mark.parametrize(
    "no_text",
    [
        "Koble sømløst til leverandøren.",
        "Vi hjelper deg å utnytte potensialet.",
        "En robust løsning for betalinger.",
        "Vennligst lim inn nøkkelen.",
        "Ta betalingene dine til neste nivå.",
    ],
)
def test_banned_norwegian_phrases(no_text: str) -> None:
    problems = check(GOOD_EN, {**GOOD_NO, "a.body": no_text})
    assert any("banned phrase" in p for p in problems), problems


def test_whole_phrase_only() -> None:
    # "unlock" must not match inside another word; "pleased" is not "please".
    assert check({**GOOD_EN, "a.body": "We are pleased. Unlockable levels."}, GOOD_NO) == []


def test_emoji_is_rejected() -> None:
    assert any("emoji" in p for p in check({**GOOD_EN, "a.body": "Done \U0001f389"}, GOOD_NO))


def test_exclamation_limits() -> None:
    assert check({**GOOD_EN, "a.body": "Nice!"}, GOOD_NO) == []
    assert any("exclamation" in p for p in check({**GOOD_EN, "a.body": "Nice! Great!"}, GOOD_NO))
    assert any("exclamation" in p for p in check({**GOOD_EN, "a.title": "Welcome!"}, GOOD_NO))
    assert any(
        "exclamation" in p
        for p in check({**GOOD_EN, "x.error.key": "Oops!"}, {**GOOD_NO, "x.error.key": "Å nei"})
    )


def test_em_dash_limits() -> None:
    assert check({**GOOD_EN, "a.body": "One thing — and done."}, GOOD_NO) == []
    assert any("em dash" in p for p in check({**GOOD_EN, "a.body": "A — b — c."}, GOOD_NO))
    assert any("em dash" in p for p in check({**GOOD_EN, "a.title": "A — B"}, GOOD_NO))


def test_all_caps_words() -> None:
    assert any("ALL CAPS" in p for p in check({**GOOD_EN, "a.body": "This is VERY good."}, GOOD_NO))
    assert check({**GOOD_EN, "a.body": "Use the API and the CLI. Costs {fee} USD."}, GOOD_NO) == []


def test_key_parity() -> None:
    problems = check({**GOOD_EN, "only.en": "Hello there"}, GOOD_NO)
    assert any("only.en" in p and "missing in no" in p for p in problems)
    problems = check(GOOD_EN, {**GOOD_NO, "only.nb": "Hei der"})
    assert any("only.nb" in p and "missing in en" in p for p in problems)


def test_translation_identical_to_en_is_flagged_unless_allowlisted() -> None:
    same = {**GOOD_EN, "a.body": "Check your site before you apply."}
    assert any("identical" in p for p in check(same, dict(same)))
    assert check({**GOOD_EN, "k.name": "SaaS"}, {**GOOD_NO, "k.name": "SaaS"}) == []
    assert check({**GOOD_EN, "k.n": "{fee}"}, {**GOOD_NO, "k.n": "{fee}"}) == []


def test_repository_copy_is_clean() -> None:
    pairs = [(ROOT / a, ROOT / b) for a, b in RULES["scan"]]
    assert len(pairs) == 8
    assert lint.run(pairs, RULES) == []


def test_cli_exit_codes(tmp_path: Path) -> None:
    en, nb = tmp_path / "en.json", tmp_path / "no.json"
    en.write_text(json.dumps({"a.body": "Seamless billing."}))
    nb.write_text(json.dumps({"a.body": "Greit nok."}))
    assert lint.main([str(en), str(nb)]) == 1
    en.write_text(json.dumps({"a.body": "Billing that works."}))
    assert lint.main([str(en), str(nb)]) == 0


@pytest.mark.parametrize(
    ("lang", "text"),
    [
        ("pl", "Połącz bezproblemowo z dostawcą."),
        ("sv", "Koppla sömlöst till leverantören."),
        ("de", "Nahtlos mit dem Anbieter verbinden."),
    ],
)
def test_banned_phrases_in_other_languages(lang: str, text: str) -> None:
    good = {"a.body": "Test.", "a.title": "Test"}
    problems = lint.lint_pair(GOOD_EN, {**GOOD_EN, "a.body": text}, RULES, ("en", lang), lang)
    assert any("banned phrase" in p for p in problems), (good, problems)
