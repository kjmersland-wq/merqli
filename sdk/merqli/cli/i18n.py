"""CLI language: follows ``LC_ALL``/``LANG`` (en, no/nb/nn, pl, sv, de), falls back to English."""

from __future__ import annotations

import os

from merqli.messages import normalize_lang, render


def lang() -> str:
    return normalize_lang(os.environ.get("LC_ALL") or os.environ.get("LANG") or "en")


def t(key: str, **params: object) -> str:
    return render(lang(), key, dict(params) if params else None)
