from __future__ import annotations

import re

import pytest

from merqli.messages import LANGS, catalog
from merqli.scan.checks import OUTCOMES
from merqli.scan.models import CHECK_IDS


def test_every_check_has_outcomes() -> None:
    assert set(OUTCOMES) == set(CHECK_IDS)


@pytest.mark.parametrize("lang", LANGS)
def test_every_check_outcome_has_a_message(lang: str) -> None:
    cat = catalog(lang)
    missing = [
        key
        for cid, outs in OUTCOMES.items()
        for key in [f"scan.check.{cid}.title", *(f"scan.check.{cid}.{o}" for o in outs)]
        if key not in cat
    ]
    assert missing == []


def test_languages_have_identical_keys_and_placeholders() -> None:
    en, nb = catalog("en"), catalog("nb")
    assert set(en) == set(nb)
    for key in en:
        assert set(re.findall(r"\{(\w+)\}", en[key])) == set(re.findall(r"\{(\w+)\}", nb[key])), key
