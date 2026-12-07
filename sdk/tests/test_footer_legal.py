"""Footer and legal pages: locale copy, dynamic year, no street address in the footer."""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LANGS = ("en", "no", "pl", "sv", "de")


def locale(code: str) -> dict[str, str]:
    return json.loads((ROOT / "locales" / f"{code}.json").read_text(encoding="utf-8"))


def test_footer_copy_matches_spec_and_year_is_a_placeholder() -> None:
    en, nb = locale("en"), locale("no")
    assert en["footer.copyright"] == (
        "© {year} Merqli · Developed and operated by Kjell Mersland, Gąbin, Poland"
    )
    assert nb["footer.copyright"] == (
        "© {year} Merqli · Utviklet og drevet av Kjell Mersland, Gąbin, Polen"
    )
    keys = ("footer.legal", "footer.privacy", "footer.terms", "footer.refund", "footer.contact")
    assert [en[k] for k in keys] == ["Legal notice", "Privacy", "Terms", "Refunds", "Contact"]
    assert [nb[k] for k in keys] == [
        "Juridisk informasjon",
        "Personvern",
        "Vilkår",
        "Refusjon",
        "Kontakt",
    ]
    layout = (ROOT / "web/src/components/Layout.tsx").read_text(encoding="utf-8")
    assert "new Date().getFullYear()" in layout
    for code in LANGS:
        assert not re.search(r"\b20\d\d\b", locale(code)["footer.copyright"])


def test_street_address_only_on_legal_page() -> None:
    for code in LANGS:
        for key, value in locale(code).items():
            if key.startswith("footer."):
                assert "Kościuszki" not in value
    layout = (ROOT / "web/src/components/Layout.tsx").read_text(encoding="utf-8")
    assert "Kościuszki" not in layout


def test_legal_notice_content_and_draft_marker() -> None:
    for code in LANGS:
        data = locale(code)
        assert "Kościuszki 2 m. 6, 09-530 Gąbin" in data["legal.operator.body"]
        assert "mailto:{hello}" in data["legal.contact.body"]
        assert "Dodo Payments" in data["legal.payments.body"]
        assert "legal.draft" not in data
    assert "private individual" in locale("en")["legal.status.body"]
    assert "privatperson" in locale("no")["legal.status.body"]


def test_privacy_and_terms_are_real_drafts() -> None:
    for code in LANGS:
        data = locale(code)
        for name in ("privacy", "terms"):
            assert f"{name}.stub" not in data
            assert any(k.startswith(f"{name}.") and k.endswith(".body") for k in data)
