"""The step-by-step guide must agree with the tool and with the data file."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from merqli.connect import has_ops
from merqli.core.check import GUIDE_PROVIDERS
from merqli.match import load_provider_data

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "web"


def ts_providers() -> list[str]:
    text = (WEB / "src/guide/providers.ts").read_text(encoding="utf-8")
    block = re.search(r"GUIDE_PROVIDERS = \[(.*?)\] as const", text, re.S)
    assert block
    return re.findall(r'"(\w+)"', block.group(1))


def test_python_and_web_agree_on_which_providers_have_a_guide() -> None:
    assert list(GUIDE_PROVIDERS) == ts_providers()
    data = load_provider_data()
    for pid in GUIDE_PROVIDERS:
        assert data.get(pid).connect is not None, pid


def test_ops_rule_the_guide_uses_matches_the_registry() -> None:
    """The web guide treats adapter_status == 'available' as 'an operations module exists'."""
    data = load_provider_data()
    for pid in GUIDE_PROVIDERS:
        assert has_ops(pid) == (data.get(pid).adapter_status == "available"), pid


@pytest.mark.parametrize("lang", ["en", "no", "pl", "sv", "de"])
def test_guide_strings_exist_in_every_language_with_the_same_placeholders(lang: str) -> None:
    en = json.loads((ROOT / "locales/en.json").read_text(encoding="utf-8"))
    other = json.loads((ROOT / "locales" / f"{lang}.json").read_text(encoding="utf-8"))
    keys = [
        k for k in en if k.startswith(("guide.", "meta.guide", "nav.guide", "start.connect.guide"))
    ]
    assert len(keys) > 60
    for key in keys:
        assert key in other, key
        assert set(re.findall(r"\{(\w+)\}", en[key])) == set(
            re.findall(r"\{(\w+)\}", other[key])
        ), key


def test_nav_and_report_link_to_the_guide() -> None:
    pinned = {"en": "Guide", "no": "Veiviser", "pl": "Przewodnik", "sv": "Guide", "de": "Anleitung"}
    for code, word in pinned.items():
        data = json.loads((ROOT / "locales" / f"{code}.json").read_text(encoding="utf-8"))
        assert data["nav.guide"] == word, code
    layout = (WEB / "src/components/Layout.tsx").read_text(encoding="utf-8")
    assert layout.index("nav.docs") < layout.index("nav.guide") < layout.index("footer")
    for place in ("src/start/ConnectPanel.tsx", "src/start/report.ts"):
        assert "guide" in (WEB / place).read_text(encoding="utf-8").lower(), place


@pytest.mark.parametrize("lang", ["en", "no", "pl", "sv", "de"])
def test_cli_report_names_the_guide_for_the_best_provider(lang: str) -> None:
    from merqli.core.check import build_report, report_markdown
    from merqli.match import Answers

    report = build_report(Answers(country="PL", entity="individual"), None)
    best = report.recommendation.best
    assert best in GUIDE_PROVIDERS
    text = report_markdown(report, lang)
    prefix = "" if lang == "en" else f"/{lang}"
    assert f"https://merqli.com{prefix}/guide/{best}" in text
