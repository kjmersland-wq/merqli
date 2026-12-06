"""Money and date formatting is the same in Python and in the web app (format-core.ts).

The web test (web/src/match/match.test.ts) reads the same golden file.
"""

from __future__ import annotations

import json
import os
from datetime import date
from pathlib import Path

from merqli.core.check import format_date
from merqli.money import Money

GOLDEN = Path(__file__).parent / "golden" / "format_cases.json"
LANGS = ("en", "no", "pl", "sv", "de")
AMOUNTS = (0, 5, -5, 99, 100, 123456, 100000000, -123456)
CURRENCIES = ("usd", "eur", "nok", "pln")
DATES = ("2026-01-05", "2026-02-28", "2026-03-01", "2026-09-30", "2026-12-06")


def build() -> dict[str, list[dict[str, str | int]]]:
    money = [
        {"lang": lang, "amount": a, "currency": c, "text": Money(amount=a, currency=c).format(lang)}
        for lang in LANGS
        for a in AMOUNTS
        for c in CURRENCIES
    ]
    dates = [
        {"lang": lang, "iso": d, "text": format_date(lang, date.fromisoformat(d))}
        for lang in LANGS
        for d in DATES
    ]
    return {"money": money, "dates": dates}


def test_golden_file_matches_python() -> None:
    current = build()
    if os.environ.get("MERQLI_UPDATE_GOLDEN") == "1":
        GOLDEN.write_text(
            json.dumps(current, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    assert json.loads(GOLDEN.read_text(encoding="utf-8")) == current


def test_spec_examples() -> None:
    usd = Money(amount=123456, currency="usd")
    assert [usd.format(lang) for lang in LANGS] == [
        "1,234.56 USD",
        "1\u00a0234,56 USD",
        "1\u00a0234,56 USD",
        "1\u00a0234,56 USD",
        "1.234,56 USD",
    ]
    assert [format_date(lang, date(2026, 12, 6)) for lang in LANGS] == [
        "6 Dec 2026",
        "6. des. 2026",
        "6 gru 2026",
        "6 dec. 2026",
        "6. Dez. 2026",
    ]
    assert format_date("nb", date(2026, 12, 6)) == "6. des. 2026"  # alias
