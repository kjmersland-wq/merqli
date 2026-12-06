"""Every locale must define exactly the same keys as English (the source locale)."""

import json
from pathlib import Path

import pytest

LOCALES = Path(__file__).resolve().parents[2] / "locales"


def load(code: str) -> dict[str, str]:
    data = json.loads((LOCALES / f"{code}.json").read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


OTHERS = ("no", "pl", "sv", "de")


@pytest.mark.parametrize("code", OTHERS)
def test_locale_has_same_keys_as_en(code: str) -> None:
    en, other = load("en"), load(code)
    assert set(en) == set(other), {
        f"missing_in_{code}": sorted(set(en) - set(other)),
        f"extra_in_{code}": sorted(set(other) - set(en)),
    }


def test_no_empty_strings() -> None:
    for code in ("en", *OTHERS):
        empty = [k for k, v in load(code).items() if not v.strip()]
        assert not empty, f"{code}: empty values for {empty}"
