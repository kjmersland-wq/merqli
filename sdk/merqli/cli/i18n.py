"""CLI language: follows ``LANG`` (nb, no, nn give Norwegian), falls back to English."""

from __future__ import annotations

import os

from merqli.messages import render


def lang() -> str:
    code = (os.environ.get("LC_ALL") or os.environ.get("LANG") or "en").lower()[:2]
    return "nb" if code in ("nb", "no", "nn") else "en"


def t(key: str, **params: object) -> str:
    return render(lang(), key, dict(params) if params else None)
