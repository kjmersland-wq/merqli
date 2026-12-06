#!/usr/bin/env python3
"""Locale gate for Merqli (stdlib only).

Checks every locale in locales/ and locales/sdk/ against English:
  * same key set, no empty values
  * same {placeholders}, same markdown link targets, same number of backticks
  * no emoji, <=1 "!" and <=1 em dash per string (none in headings/errors)
  * no ALL-CAPS words except acronyms
  * <=70 chars for meta titles, 40-170 for meta descriptions
Run from the repo root:  python tools/validate_locales.py [--locales-dir locales]
Exit code 1 on any problem. Extra per-language banned phrases live in BANNED below
(scripts/copy_rules.yaml holds the same lists for lint_copy.py).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

LANGS = ("en", "no", "pl", "sv", "de")
BANNED = {
    "no": [
        "sømløs",
        "sømløst",
        "utnytte potensialet",
        "i dagens digitale landskap",
        "revolusjonerende",
        "banebrytende",
        "skreddersydd løsning",
        "levere verdi",
        "låse opp",
        "helhetlig",
        "innovativ",
        "digital reise",
        "på daglig basis",
        "adressere",
        "booste",
        "vennligst",
    ],
    "pl": [
        "bezproblemowy",
        "bezproblemowo",
        "wykorzystaj potencjał",
        "odblokuj",
        "rewolucyjny",
        "przełomowy",
        "innowacyjny",
        "kompleksowe rozwiązanie",
        "w dzisiejszym cyfrowym świecie",
        "podnieś na wyższy poziom",
        "proszę",
        "holistyczny",
    ],
    "sv": [
        "sömlös",
        "sömlöst",
        "utnyttja potentialen",
        "i dagens digitala landskap",
        "revolutionerande",
        "banbrytande",
        "skräddarsydd lösning",
        "lås upp",
        "holistisk",
        "innovativ",
        "digital resa",
        "vänligen",
    ],
    "de": [
        "nahtlos",
        "nahtlose",
        "potenzial nutzen",
        "in der heutigen digitalen welt",
        "revolutionär",
        "bahnbrechend",
        "maßgeschneiderte lösung",
        "ganzheitlich",
        "innovativ",
        "digitale reise",
        "bitte",
    ],
    "en": [
        "seamless",
        "seamlessly",
        "leverage",
        "unlock",
        "empower",
        "elevate",
        "robust",
        "delve",
        "supercharge",
        "streamline",
        "harness",
        "unleash",
        "cutting-edge",
        "game-changer",
        "world-class",
        "holistic",
        "please",
    ],
}
CAPS_OK = {
    "API",
    "CLI",
    "MCP",
    "VAT",
    "MVA",
    "ENK",
    "AS",
    "PL",
    "NO",
    "SDK",
    "USD",
    "EUR",
    "GBP",
    "NOK",
    "PLN",
    "SEK",
    "DKK",
    "CHF",
    "URL",
    "HTTP",
    "HTTPS",
    "DNS",
    "AI",
    "KI",
    "HTML",
    "UK",
    "US",
    "DE",
    "SE",
    "DK",
    "JDG",
    "ISO",
    "CDN",
    "WAF",
    "JSON",
    "MIT",
    "CSS",
    "ID",
    "PDF",
    "TLS",
    "SSL",
    "IP",
    "OAuth",
    "GO",
    "LIVE",
    "EEA",
    "EU",
    "OSS",
    "KYC",
    "NB",
    "EN",
    "OK",
    "SPA",
    "JS",
    "XML",
    "YAML",
    "GDPR",
    "CSV",
    "UODO",
    "README",
    "SVG",
    "COMPLIANCE",
    "RODO",
    "DSGVO",
    "MOR",
    "SV",
    "UE",
    "AB",
    "GMBH",
}
# values that may equal English (placeholders-only strings, shared words)
IDENTICAL_OK_KEYS = re.compile(
    r"^(start\.tax\.payout_example|connect\.plan\.header|meta\.guide\.title|app\.name|lang\..*|start\.url\.placeholder)$"
)
CAPS = re.compile(r"(?<![\w{])[A-ZÆØÅÄÖÜĄĆĘŁŃÓŚŹŻ]{2,}(?![\w}])")
PH = re.compile(r"\{\w+\}")
EMOJI = re.compile("[\U0001f300-\U0001faff\u2600-\u27bf]")
STRICT = re.compile(
    r"(^|\.)(title|eyebrow|heading)$|(^|\.)error(\.|$)|rate_limited|\.failed$|unavailable"
)


def load(root: Path, lang: str) -> dict[str, str]:
    out: dict[str, str] = {}
    # Repo layout: locales/<lang>.json and sdk/merqli/data/messages.<lang>.json. The delivery
    # layout (locales/sdk/messages.<lang>.json) is used when it exists.
    sdk = root / "sdk"
    if not sdk.is_dir():
        sdk = root.resolve().parent / "sdk" / "merqli" / "data"
    for p in (root / f"{lang}.json", sdk / f"messages.{lang}.json"):
        out.update(json.loads(p.read_text(encoding="utf-8")))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--locales-dir", default="locales")
    root = Path(ap.parse_args().locales_dir)
    en = load(root, "en")
    problems = 0
    for lang in LANGS:
        d = load(root, lang)
        for k in sorted(set(en) ^ set(d)):
            print(f"{lang}:{k}: key parity with en")
            problems += 1
        for k, v in d.items():
            e = en.get(k)
            if e is None:
                continue
            msgs = []
            if not v.strip():
                msgs.append("empty")
            if sorted(PH.findall(v)) != sorted(PH.findall(e)) and not k.startswith("lang."):
                msgs.append("placeholders differ")
            if re.findall(r"\]\(([^)\s]+)\)", v) != re.findall(r"\]\(([^)\s]+)\)", e):
                msgs.append("link targets differ")
            if v.count("`") != e.count("`"):
                msgs.append("backticks differ")
            if EMOJI.search(v):
                msgs.append("emoji")
            strict = bool(STRICT.search(k))
            if v.count("!") > (0 if strict else 1):
                msgs.append("too many !")
            if v.count("\u2014") > (0 if strict else 1):
                msgs.append("too many em dashes")
            for w in CAPS.findall(PH.sub("", v)):
                if w not in CAPS_OK:
                    msgs.append(f"ALL CAPS {w}")
            for phrase in BANNED.get(lang, []):
                if re.search(r"(?<!\w)" + re.escape(phrase) + r"(?!\w)", v, re.I):
                    msgs.append(f"banned '{phrase}'")
            if (
                lang != "en"
                and v == e
                and len(v) > 12
                and not IDENTICAL_OK_KEYS.match(k)
                and not re.match(r"^[\w .:/{}()|,-]+$", v)
            ):
                msgs.append("identical to en (untranslated?)")
            m = re.fullmatch(r"meta\.([\w.]+)\.(title|description)", k)
            if m and m.group(1) != "notfound":
                n = len(
                    v.replace("{hello}", "hello@merqli.com")
                    .replace("{support}", "support@merqli.com")
                    .replace("{provider}", "Freemius")
                )
                if m.group(2) == "title" and not 10 <= n <= 70:
                    msgs.append(f"meta title length {n}")
                if m.group(2) == "description" and not 40 <= n <= 170:
                    msgs.append(f"meta description length {n}")
            for msg in msgs:
                print(f"{lang}:{k}: {msg}")
                problems += 1
    print(f"{problems} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
