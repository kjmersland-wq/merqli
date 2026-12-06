"""Every locale must define exactly the same keys as English (the source locale)."""

import json
from pathlib import Path

LOCALES = Path(__file__).resolve().parents[2] / "locales"


def load(code: str) -> dict[str, str]:
    data = json.loads((LOCALES / f"{code}.json").read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def test_nb_has_same_keys_as_en() -> None:
    en, nb = load("en"), load("nb")
    assert set(en) == set(nb), {
        "missing_in_nb": sorted(set(en) - set(nb)),
        "extra_in_nb": sorted(set(nb) - set(en)),
    }


def test_no_empty_strings() -> None:
    for code in ("en", "nb"):
        empty = [k for k, v in load(code).items() if not v.strip()]
        assert not empty, f"{code}: empty values for {empty}"
